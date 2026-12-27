"""Read and tidy one mailbox over IMAP. Nothing is ever sent or deleted."""

from __future__ import annotations

import contextlib
import email
import email.policy
import imaplib
import re
import ssl
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from html import unescape

from . import microsoft
from .files import plain

TIMEOUT = 25
READ_BYTES = 40_000
MAX_READ = 25
MAX_SORTED = 200
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

SERVERS = {
    "gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com",
    "orange.fr": "imap.orange.fr", "wanadoo.fr": "imap.orange.fr",
    "free.fr": "imap.free.fr", "sfr.fr": "imap.sfr.fr", "neuf.fr": "imap.sfr.fr",
    "bbox.fr": "imap4.bbox.fr", "laposte.net": "imap.laposte.net",
    "yahoo.com": "imap.mail.yahoo.com", "yahoo.fr": "imap.mail.yahoo.com", "ymail.com": "imap.mail.yahoo.com",
    "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com", "mac.com": "imap.mail.me.com",
    "gmx.fr": "imap.gmx.com", "gmx.com": "imap.gmx.com", "aol.com": "imap.aol.com",
}
_APP_PASSWORD = {
    "imap.gmail.com": "https://myaccount.google.com/apppasswords",
    "imap.mail.yahoo.com": "https://login.yahoo.com/account/security",
    "imap.mail.me.com": "https://account.apple.com",
}

# Folder names stay in plain ASCII: IMAP encodes accents in its own way.
NEWSLETTERS, BILLS, ORDERS, SOCIAL = "Newsletters", "Factures", "Commandes", "Reseaux sociaux"
_BILL = re.compile(r"\b(factures?|invoices?|quittances?|echeances?|prelevements?|recu de paiement|avis d echeance|receipt)\b")
_ORDER = re.compile(r"\b(commandes?|colis|livraisons?|livre|expedie|expedition|suivi|order|shipped|delivery|tracking)\b")
_ACCOUNT = re.compile(r"\b(codes?|mots? de passe|password|connexion|securite|security|verification|verifier|verify|sign in|alerte)\b")
_SOCIAL = re.compile(r"(^|\.)(facebookmail|facebook|instagram|linkedin|twitter|x|tiktok|pinterest|snapchat|discord|youtube)\.com$")


class MailUnavailable(Exception):
    """The mailbox cannot be used now; the message is safe to show."""


def check_address(address: object) -> str:
    if not isinstance(address, str) or not re.fullmatch(r"[^\s@\"\\]+@[^\s@\"\\]+\.[^\s@\"\\]+", address.strip()):
        raise ValueError("L'adresse e-mail n'est pas valide.")
    return address.strip()


@dataclass(frozen=True, slots=True)
class MailAccount:
    address: str
    password: str
    host: str
    # With a token, "password" holds the short-lived access Microsoft just gave.
    token: bool = False

    @classmethod
    def create(cls, address: object, password: object, host: object = None) -> MailAccount:
        address = check_address(address)
        domain = address.rsplit("@", 1)[1].lower()
        if microsoft.handles(domain):
            raise ValueError("Cette boîte se relie avec un code Microsoft, pas avec un mot de passe.")
        if not isinstance(password, str) or not password.strip() or len(password) > 256 or not password.isprintable():
            raise ValueError("Le mot de passe est vide ou contient des caractères non pris en charge.")
        if host is not None and not isinstance(host, str):
            raise ValueError("Le serveur de messagerie n'est pas valide.")
        server = (host or "").strip().lower() or SERVERS.get(domain, "")
        if not server:
            raise ValueError("Valko ne connaît pas ce fournisseur. Indiquez son serveur IMAP, par exemple imap.exemple.fr.")
        if not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z0-9-]+", server):
            raise ValueError("Le serveur de messagerie n'est pas valide.")
        if server in _APP_PASSWORD:
            password = re.sub(r"\s+", "", password)  # Shown in groups of four letters.
        return cls(address, password, server)


@dataclass(frozen=True, slots=True)
class MailItem:
    uid: str
    sender: str
    address: str
    subject: str
    date: datetime | None
    message_id: str
    category: str | None
    text: str
    unread: bool


def _header(message: EmailMessage, name: str) -> str:
    try:
        return " ".join(str(message.get(name) or "").split())
    except Exception:  # The email package raises on some broken headers.
        return ""


def _body(message: EmailMessage) -> str:
    try:
        part = message.get_body(preferencelist=("plain", "html"))
        if part is None:
            return ""
        text = part.get_content()
    except Exception:  # Cut or badly declared parts are common in real mail.
        return ""
    if not isinstance(text, str):
        return ""
    if part.get_content_subtype() == "html":
        text = unescape(re.sub(r"(?is)<(script|style|head)\b.*?</\1>|<[^>]*>", " ", text))
    text = re.sub(r"https?://\S+", "", text)
    text = re.split(r"(?m)^\s*(?:>|-{2,}\s*$|Le .{5,80} a écrit\s*:|On .{5,80} wrote:)", text, maxsplit=1)[0]
    # Invisible characters fill the preview line of advertising mail.
    return " ".join(re.sub(r"[\u00ad\u034f\u200b-\u200f\u2060\ufeff]", "", text).split())


def category_of(message: EmailMessage) -> str | None:
    """Folder where a message can wait, or None when it deserves the inbox."""
    subject = plain(_header(message, "Subject"))
    address = parseaddr(_header(message, "From"))[1].lower()
    domain = address.rpartition("@")[2]
    automatic = bool(
        message.get("List-Unsubscribe") or message.get("List-Id")
        or _header(message, "Precedence").lower() in {"bulk", "list", "junk"}
    )
    robot = automatic or bool(re.match(r"(no|ne|pas)[-_.]?(de[-_.]?)?(reply|repl|repondre|reponse|pas[-_.]?repondre)", address))
    if not robot:
        return None  # Written by a person.
    if _ACCOUNT.search(subject):
        return None
    if _BILL.search(subject):
        return BILLS
    if _ORDER.search(subject):
        return ORDERS
    if _SOCIAL.search(domain):
        return SOCIAL
    return NEWSLETTERS if automatic else None


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _since(days: int) -> str:
    day = datetime.now(timezone.utc) - timedelta(days=days)
    return f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}"


class Mailbox:
    """One IMAP session."""

    def __init__(self, connection: imaplib.IMAP4, account: MailAccount) -> None:
        self._imap = connection
        self.account = account

    @classmethod
    @contextlib.contextmanager
    def open(cls, account: MailAccount) -> Iterator[Mailbox]:
        try:
            connection = imaplib.IMAP4_SSL(account.host, ssl_context=ssl.create_default_context(), timeout=TIMEOUT)
        except (OSError, imaplib.IMAP4.error) as exc:
            raise MailUnavailable(f"Le serveur {account.host} ne répond pas. Vérifiez la connexion Internet.") from exc
        try:
            try:
                if account.token:
                    connection.authenticate(
                        "XOAUTH2", lambda _: f"user={account.address}\x01auth=Bearer {account.password}\x01\x01".encode(),
                    )
                else:
                    connection.login(account.address, account.password)
            except (imaplib.IMAP4.error, UnicodeError) as exc:
                if account.token:
                    raise MailUnavailable(
                        "Microsoft refuse l'accès à cette boîte. Vérifiez que le code a été tapé avec le compte "
                        f"{account.address}, et que l'accès IMAP est activé dans les réglages d'Outlook.com."
                    ) from exc
                page = _APP_PASSWORD.get(account.host)
                raise MailUnavailable(
                    "La messagerie refuse la connexion. " + (
                        f"Elle demande un mot de passe d'application, à créer ici : {page}" if page
                        else "Vérifiez l'adresse et le mot de passe, et que l'accès IMAP est activé chez votre fournisseur."
                    )
                ) from exc
            yield cls(connection, account)
        except (OSError, imaplib.IMAP4.error) as exc:
            raise MailUnavailable("La messagerie a coupé la connexion. Réessayez dans une minute.") from exc
        finally:
            with contextlib.suppress(OSError, imaplib.IMAP4.error):
                connection.logout()

    def _ok(self, answer: tuple[str, list]) -> list:
        status, data = answer
        if status != "OK":
            raise MailUnavailable("La messagerie a refusé une opération.")
        return data

    def _select(self, folder: str, *, readonly: bool) -> str:
        self._ok(self._imap.select(_quote(folder), readonly=readonly))
        data = self._imap.response("UIDVALIDITY")[1]
        return data[0].decode() if data and data[0] else ""

    def _search(self, *criteria: str) -> list[str]:
        data = self._ok(self._imap.uid("SEARCH", *criteria))
        return data[0].decode().split() if data and data[0] else []

    def _fetch(self, uids: list[str], what: str) -> Iterator[tuple[str, bytes, bytes]]:
        for start in range(0, len(uids), 50):
            data = self._ok(self._imap.uid("FETCH", ",".join(uids[start:start + 50]), f"(UID FLAGS {what})"))
            for index, item in enumerate(data):
                if not isinstance(item, tuple):
                    continue
                # Some servers write the UID or the flags after the message.
                tail = data[index + 1] if index + 1 < len(data) and isinstance(data[index + 1], bytes) else b""
                about = item[0] + b" " + tail
                uid = re.search(rb"\bUID (\d+)", about)
                if uid:
                    yield uid.group(1).decode(), about, item[1]

    def _read(self, uids: list[str], what: str) -> list[MailItem]:
        items = []
        for uid, about, raw in self._fetch(uids, what):
            message = email.message_from_bytes(raw, policy=email.policy.default)
            name, address = parseaddr(_header(message, "From"))
            try:
                date = parsedate_to_datetime(_header(message, "Date"))
                date = date if date.tzinfo else date.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError, IndexError):
                date = None
            items.append(MailItem(
                uid, (name or address or "Inconnu")[:80], address[:200], _header(message, "Subject")[:200] or "(sans objet)",
                date, _header(message, "Message-ID"), category_of(message), _body(message), b"\\Seen" not in about,
            ))
        items.sort(key=lambda item: int(item.uid), reverse=True)
        return items

    def recent(self, *, days: int = 3, query: str = "") -> tuple[list[MailItem], int]:
        """Unread messages first, else the latest ones. Return them and how many are unread."""
        self._select("INBOX", readonly=True)
        what = f"BODY.PEEK[]<0.{READ_BYTES}>"
        if query:
            # Servers disagree on accents in a search: the filter is done here.
            wanted = plain(query).split()
            uids = self._search("SINCE", _since(90))[-MAX_SORTED:]
            headers = "BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)]"
            found = [
                item.uid for item in self._read(uids, headers)
                if all(word in plain(f"{item.sender} {item.address} {item.subject}") for word in wanted)
            ]
            return self._read(found[:MAX_READ], what) if found else [], 0
        unread = self._search("UNSEEN", "SINCE", _since(days))
        uids = unread[-MAX_READ:] or self._search("SINCE", _since(days))[-10:]
        return self._read(uids, what) if uids else [], len(unread)

    def plan(self, *, days: int = 30) -> tuple[str, list[dict[str, str]]]:
        """List the automatic messages of the inbox that can wait in a folder."""
        validity = self._select("INBOX", readonly=True)
        uids = self._search("SINCE", _since(days))[-MAX_SORTED:]
        headers = "BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID LIST-UNSUBSCRIBE LIST-ID PRECEDENCE)]"
        return validity, [
            {"uid": item.uid, "folder": item.category, "name": f"{item.sender} : {item.subject}", "message_id": item.message_id}
            # Without an identifier, the move could not be undone.
            for item in (self._read(uids, headers) if uids else ())
            if item.category and item.message_id
        ]

    def check(self) -> None:
        self._select("INBOX", readonly=True)

    def _delimiter(self) -> str:
        for row in self._ok(self._imap.list('""', '""')):
            match = re.search(rb'\) "(.)"', row or b"")
            if match:
                return match.group(1).decode()
        return "/"

    def _move(self, uids: list[str], folder: str) -> None:
        capabilities = {str(item).upper() for item in self._capabilities()}
        for start in range(0, len(uids), 50):
            group = ",".join(uids[start:start + 50])
            if "MOVE" in capabilities:
                self._ok(self._imap.uid("MOVE", group, _quote(folder)))
            elif "UIDPLUS" in capabilities:
                self._ok(self._imap.uid("COPY", group, _quote(folder)))
                self._ok(self._imap.uid("STORE", group, "+FLAGS.SILENT", "(\\Deleted)"))
                self._ok(self._imap.uid("EXPUNGE", group))
            else:
                # A plain EXPUNGE would also erase messages Valko did not choose.
                raise MailUnavailable("Cette messagerie ne permet pas de déplacer un message sans risque.")

    def _capabilities(self) -> list[str]:
        # Servers announce more once the owner is signed in.
        return b" ".join(self._ok(self._imap.capability())).decode().split()

    def apply(self, validity: str, moves: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[str]]:
        """Move the planned messages into folders grouped under « Valko »."""
        separator = self._delimiter()
        if self._select("INBOX", readonly=False) != validity:
            raise MailUnavailable("La boîte de réception a changé depuis cette proposition. Demandez un nouveau tri.")
        # The number of a message is checked against its identifier before moving it.
        uids = [move["uid"] for move in moves]
        present = {item.uid: item.message_id for item in self._read(uids, "BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)]")} if uids else {}
        done: list[dict[str, str]] = []
        skipped = [move["name"] for move in moves if present.get(move["uid"]) != move["message_id"]]
        groups: dict[str, list[dict[str, str]]] = {}
        for move in moves:
            if present.get(move["uid"]) == move["message_id"]:
                groups.setdefault(move["folder"], []).append(move)
        for folder, items in groups.items():
            target = f"Valko{separator}{folder}"
            self._imap.create(_quote(target))  # Refused when it already exists: the move tells.
            with contextlib.suppress(imaplib.IMAP4.error):
                self._imap.subscribe(_quote(target))
            try:
                self._move([item["uid"] for item in items], target)
            except (MailUnavailable, OSError, imaplib.IMAP4.error):
                if not done:
                    raise
                skipped.extend(item["name"] for item in items)
                continue
            done.extend({"message_id": item["message_id"], "folder": target, "name": item["name"]} for item in items)
        return done, skipped

    def undo(self, done: list[dict[str, str]]) -> tuple[int, list[str]]:
        """Bring the moved messages back to the inbox."""
        restored, missing = 0, []
        folders: dict[str, dict[str, str]] = {}
        for move in done:
            folders.setdefault(move["folder"], {})[move["message_id"]] = move["name"]
        for folder, wanted in folders.items():
            try:
                self._select(folder, readonly=False)
                uids = self._search("ALL")[-2_000:]
                found = {
                    item.message_id: item.uid
                    for item in (self._read(uids, "BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)]") if uids else ())
                    if item.message_id in wanted
                }
                if found:
                    self._move(list(found.values()), "INBOX")
            except (MailUnavailable, imaplib.IMAP4.error):
                missing.extend(wanted.values())
                continue
            restored += len(found)
            missing.extend(name for identifier, name in wanted.items() if identifier not in found)
        return restored, missing


__all__ = ["MailAccount", "MailItem", "MailUnavailable", "Mailbox", "category_of", "check_address"]
