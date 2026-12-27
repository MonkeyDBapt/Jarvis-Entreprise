"""Free web search and page reading, without any account or key."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from jarvis.integrations.web import WebIntegration

from .files import words

SEARCH_TIMEOUT = 12
PAGE_TIMEOUT = 8.0
MAX_PAGE_BYTES = 1_500_000
MAX_REDIRECTS = 4
READ_PAGES = 3
_USER_AGENT = "Mozilla/5.0 (compatible; Valko; personal assistant)"
_SKIPPED = frozenset(("script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside", "form", "button", "select", "iframe"))
_BLOCKS = frozenset(("p", "li", "h1", "h2", "h3", "h4", "td", "th", "blockquote", "pre", "dd", "dt", "figcaption", "div", "section", "article", "br", "tr"))
_VOID = frozenset(("br", "img", "hr", "input", "meta", "link", "source", "wbr", "area", "base", "col", "embed", "track"))


class WebUnavailable(Exception):
    """The web did not answer; the message is safe to show."""


@dataclass(frozen=True, slots=True)
class WebResult:
    title: str
    url: str
    snippet: str
    date: str = ""


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.lines: list[str] = []
        self._current: list[str] = []
        self._skipping: list[str] = []
        self._in_title = False

    def _flush(self) -> None:
        line = " ".join("".join(self._current).split())
        self._current = []
        if line:
            self.lines.append(line)

    def handle_starttag(self, tag, attrs) -> None:
        if tag in _VOID:
            if tag == "br":
                self._flush()
            return
        if tag == "title" and not self._skipping:
            self._in_title = True
        if tag in _SKIPPED:
            self._flush()
            self._skipping.append(tag)
        elif tag in _BLOCKS:
            self._flush()

    def handle_endtag(self, tag) -> None:
        if tag == "title":
            self._in_title = False
        if self._skipping and tag in self._skipping:
            # An unclosed inner tag must not hide the rest of the page.
            while self._skipping.pop() != tag:
                pass
        elif tag in _BLOCKS:
            self._flush()

    def handle_data(self, data) -> None:
        if self._in_title:
            self.title += data
        elif not self._skipping:
            self._current.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def page_text(html: str) -> tuple[str, list[str]]:
    """Return the title and the sentences of a page, without its menus."""
    parser = _TextParser()
    parser.feed(html)
    parser.close()
    lines = [line for line in dict.fromkeys(parser.lines) if len(line) >= 50 or (len(line) >= 20 and line[-1] in ".:!?")]
    return " ".join(parser.title.split())[:200], lines


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Each new address is checked before being opened.


def _public(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.port not in {None, 80, 443}:
        raise PermissionError("Adresse refusée.")
    WebIntegration._validate_public_host(parsed.hostname.lower().rstrip("."))
    # Browsers accept accents in an address, HTTP does not.
    host = parsed.hostname.encode("idna").decode("ascii")
    return urlunsplit((
        parsed.scheme, host + (f":{parsed.port}" if parsed.port else ""),
        quote(parsed.path, safe="/%:@!$&'()*+,;=~-._"), quote(parsed.query, safe="=&%:@!$'()*+,;/?~-._"), "",
    ))


def fetch_page(url: str) -> tuple[str, list[str]]:
    """Read one public page. Local and private addresses are refused, also after a redirect."""
    opener = build_opener(_NoRedirect())
    for _ in range(MAX_REDIRECTS + 1):
        address = _public(url)
        request = Request(address, headers={
            "User-Agent": _USER_AGENT, "Accept": "text/html,text/plain;q=0.9", "Accept-Language": "fr,en;q=0.7",
        })
        try:
            with opener.open(request, timeout=PAGE_TIMEOUT) as response:
                kind = response.headers.get_content_type()
                if kind not in {"text/html", "application/xhtml+xml", "text/plain"}:
                    raise ValueError("Ce n'est pas une page de texte.")
                data = response.read(MAX_PAGE_BYTES)
                charset = response.headers.get_content_charset()
        except HTTPError as exc:
            location = exc.headers.get("Location")
            if exc.code in {301, 302, 303, 307, 308} and location:
                url = urljoin(address, location)
                continue
            raise
        if charset is None:
            declared = re.search(rb"charset=[\"']?([\w-]+)", data[:4_000])
            charset = declared.group(1).decode("ascii") if declared else "utf-8"
        try:
            text = data.decode(charset, errors="replace")
        except LookupError:
            text = data.decode("utf-8", errors="replace")
        if kind == "text/plain":
            return "", [line.strip() for line in text.splitlines() if line.strip()]
        return page_text(text)
    raise PermissionError("Trop de redirections.")


def extract(lines: list[str], query: str, limit: int) -> str:
    """Keep the passages closest to the question, in the order of the page."""
    wanted = words(query)
    if sum(len(line) + 1 for line in lines) <= limit:
        return "\n".join(lines)

    def score(index: int) -> tuple[float, int]:
        present = set(words(lines[index]))
        # The beginning of an article usually carries the essential.
        return sum(word in present for word in wanted) + (1.5 if index < 3 else 0), -index

    kept: list[int] = []
    room = limit
    for index in sorted(range(len(lines)), key=score, reverse=True):
        if room < 80:
            break
        kept.append(index)
        room -= min(len(lines[index]), 600) + 1
    return "\n".join(lines[index][:600] for index in sorted(kept))[:limit]


def search(query: str, *, news: bool = False, limit: int = 6) -> list[WebResult]:
    """Ask several free search engines in turn until one of them answers."""
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException

    failure: Exception | None = None
    for kind in ("news", "text") if news else ("text",):
        try:
            client = DDGS(timeout=SEARCH_TIMEOUT)
            rows = getattr(client, kind)(query, region="fr-fr", safesearch="moderate", max_results=limit)
        except DDGSException as exc:
            failure = exc
            continue
        results = []
        for row in rows or ():
            url = str(row.get("href") or row.get("url") or "")
            if urlsplit(url).scheme in {"http", "https"}:
                results.append(WebResult(
                    " ".join(str(row.get("title") or url).split())[:200], url,
                    " ".join(str(row.get("body") or "").split())[:500], str(row.get("date") or "")[:10],
                ))
        if results:
            return results[:limit]
    if failure is not None and "No results" not in str(failure):
        raise WebUnavailable(
            "Les moteurs de recherche ne répondent pas. Vérifiez la connexion Internet, puis réessayez dans une minute."
        ) from failure
    return []


def read_results(results: list[WebResult], query: str, *, room: int) -> list[tuple[WebResult, str]]:
    """Read the first pages together, and keep the summary of the engine for the others."""
    def read(result: WebResult) -> str:
        try:
            return extract(fetch_page(result.url)[1], query, 4_000)
        except Exception:  # One unreadable page never costs the answer.
            return ""

    with ThreadPoolExecutor(max_workers=READ_PAGES) as pool:
        texts = list(pool.map(read, results[:READ_PAGES]))
    read_count = sum(1 for text in texts if text) or 1
    rest = results[READ_PAGES:]
    share = max(300, (room - sum(min(len(item.snippet), 250) for item in rest)) // read_count)
    kept = []
    for index, result in enumerate(results):
        text = texts[index] if index < len(texts) else ""
        kept.append((result, extract(text.splitlines(), query, share) if text else result.snippet[:250]))
    return [(result, text) for result, text in kept if text]


__all__ = ["WebResult", "WebUnavailable", "extract", "fetch_page", "page_text", "read_results", "search"]
