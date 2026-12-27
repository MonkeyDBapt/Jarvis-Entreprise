"""Sign in to an Outlook, Hotmail or Live mailbox with a code typed on Microsoft's page.

Microsoft refuses passwords from mail programs. Valko never sees the one of the owner: it only
receives a token limited to reading and tidying mail, which the owner can revoke at any time on
https://account.live.com/consent/Manage.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

# Public identifier of Valko at Microsoft, not a secret.
CLIENT_ID = ""
HOST = "outlook.office365.com"
_AUTHORITY = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
_SCOPE = "https://outlook.office.com/IMAP.AccessAsUser.All offline_access"
_TIMEOUT = 25
_DOMAIN = re.compile(r"^(outlook|hotmail|live|msn)\.[a-z.]+$")


class MicrosoftUnavailable(Exception):
    """The sign-in cannot continue; the message is safe to show."""


class SignInExpired(MicrosoftUnavailable):
    """The owner must sign in again."""


@dataclass(frozen=True, slots=True)
class SignIn:
    """What the owner must do, and the private code that waits for the result."""

    user_code: str
    page: str
    device_code: str
    interval: int
    expires_in: int


@dataclass(frozen=True, slots=True)
class Tokens:
    access: str
    refresh: str


def handles(domain: str) -> bool:
    return _DOMAIN.match(domain.lower()) is not None


def _client_id() -> str:
    client = os.environ.get("JARVIS_MICROSOFT_CLIENT_ID", "").strip() or CLIENT_ID
    if not client:
        raise MicrosoftUnavailable("La connexion aux boîtes Outlook, Hotmail et Live n'est pas encore activée dans cette version de Valko.")
    return client


def _post(path: str, **fields: str) -> dict[str, object]:
    request = urllib.request.Request(
        f"{_AUTHORITY}/{path}", data=urllib.parse.urlencode({"client_id": _client_id(), **fields}).encode("ascii"),
    )
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            answer = json.loads(response.read(200_000))
    except urllib.error.HTTPError as exc:
        # Microsoft explains a refusal in the body of the error.
        try:
            answer = json.loads(exc.read(200_000))
        except (OSError, ValueError):
            answer = {}
        if not isinstance(answer, dict) or not answer.get("error"):
            raise MicrosoftUnavailable("Microsoft ne répond pas correctement. Réessayez dans une minute.") from exc
    except (OSError, ValueError) as exc:
        raise MicrosoftUnavailable("Microsoft ne répond pas. Vérifiez la connexion Internet.") from exc
    if not isinstance(answer, dict):
        raise MicrosoftUnavailable("Microsoft ne répond pas correctement. Réessayez dans une minute.")
    return answer


def _tokens(answer: dict[str, object], previous: str = "") -> Tokens:
    access, refresh = answer.get("access_token"), answer.get("refresh_token") or previous
    if not isinstance(access, str) or not access or not isinstance(refresh, str) or not refresh:
        raise MicrosoftUnavailable("Microsoft n'a pas donné l'accès à la boîte mail.")
    return Tokens(access, refresh)


def start() -> SignIn:
    answer = _post("devicecode", scope=_SCOPE)
    page = answer.get("verification_uri")
    if answer.get("error") or not isinstance(page, str) or not page.startswith("https://"):
        raise MicrosoftUnavailable("Microsoft refuse d'ouvrir la connexion pour Valko.")
    try:
        return SignIn(
            str(answer["user_code"]), page, str(answer["device_code"]),
            max(1, int(answer.get("interval") or 5)), int(answer.get("expires_in") or 900),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise MicrosoftUnavailable("Microsoft ne répond pas correctement. Réessayez dans une minute.") from exc


def finish(device_code: str) -> Tokens | None:
    """Return the tokens, or None while the owner has not typed the code yet."""
    answer = _post("token", grant_type="urn:ietf:params:oauth:grant-type:device_code", device_code=device_code)
    error = answer.get("error")
    if error in {"authorization_pending", "slow_down"}:
        return None
    if error in {"authorization_declined", "access_denied"}:
        raise SignInExpired("La connexion a été refusée sur la page de Microsoft.")
    if error in {"expired_token", "code_expired", "bad_verification_code", "invalid_grant"}:
        raise SignInExpired("Le code a expiré. Demandez-en un nouveau.")
    if error:
        raise MicrosoftUnavailable("Microsoft refuse la connexion pour Valko.")
    return _tokens(answer)


def renew(refresh: str) -> Tokens:
    answer = _post("token", grant_type="refresh_token", refresh_token=refresh, scope=_SCOPE)
    if answer.get("error") in {"invalid_grant", "interaction_required"}:
        raise SignInExpired("Microsoft demande de vous reconnecter : retirez puis reliez votre boîte dans Réglages, partie « E-mails ».")
    if answer.get("error"):
        raise MicrosoftUnavailable("Microsoft refuse la connexion pour Valko.")
    return _tokens(answer, refresh)


__all__ = ["HOST", "MicrosoftUnavailable", "SignIn", "SignInExpired", "Tokens", "finish", "handles", "renew", "start"]
