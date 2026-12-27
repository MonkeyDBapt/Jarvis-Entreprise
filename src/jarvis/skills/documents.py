"""Extract readable text from the document types found on a personal computer."""

from __future__ import annotations

import re
import zipfile
from html import unescape
from pathlib import Path
from xml.etree import ElementTree

TEXT_SUFFIXES = frozenset((".txt", ".md", ".csv", ".log", ".json", ".rtf", ".html", ".htm", ".ini", ".yaml", ".yml"))
DOCUMENT_SUFFIXES = TEXT_SUFFIXES | {".pdf", ".docx", ".odt", ".pptx", ".xlsx"}
MAX_FILE_BYTES = 40_000_000
# A small archive can hide a huge document: nothing larger is unpacked.
MAX_XML_BYTES = 30_000_000
MAX_PDF_PAGES = 60


class UnreadableDocument(Exception):
    """The document has no text Valko can read; the message is safe to show."""


def _xml(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    if archive.getinfo(name).file_size > MAX_XML_BYTES:
        raise UnreadableDocument("Ce document est trop volumineux.")
    data = archive.read(name)
    if b"<!DOCTYPE" in data[:2_000] or b"<!ENTITY" in data:
        raise UnreadableDocument("Ce document contient des éléments que Valko refuse d'ouvrir.")
    return ElementTree.fromstring(data)


def _local(tag: object) -> str:
    return str(tag).rsplit("}", 1)[-1]


def _paragraphs(root: ElementTree.Element, block: tuple[str, ...], limit: int) -> str:
    """Join the text of every block element, which holds one line of the document."""
    lines: list[str] = []
    size = 0
    for element in root.iter():
        if _local(element.tag) not in block:
            continue
        parts = []
        for item in element.iter():
            name = _local(item.tag)
            if name == "tab":
                parts.append(" ")
            if item.text and (name in {"t", "span", "a"} or item is element):
                parts.append(item.text)
            if item.tail and item is not element and name in {"span", "a", "s", "line-break"}:
                parts.append(item.tail)
        line = "".join(parts).strip()
        if line:
            lines.append(line)
            size += len(line) + 1
        if size >= limit:
            break
    return "\n".join(lines)


def _numbered(names: list[str], pattern: str) -> list[str]:
    found = [(int(match.group(1)), name) for name in names if (match := re.fullmatch(pattern, name))]
    return [name for _, name in sorted(found)]


def _spreadsheet(archive: zipfile.ZipFile, limit: int) -> str:
    names = archive.namelist()
    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
        for item in _xml(archive, "xl/sharedStrings.xml"):
            shared.append("".join(node.text or "" for node in item.iter() if _local(node.tag) == "t"))
    lines: list[str] = []
    size = 0
    for sheet in _numbered(names, r"xl/worksheets/sheet(\d+)\.xml"):
        for row in _xml(archive, sheet).iter():
            if _local(row.tag) != "row":
                continue
            cells = []
            for cell in row:
                value = "".join(node.text or "" for node in cell.iter() if _local(node.tag) in {"v", "t"})
                if cell.get("t") == "s" and value.isdigit() and int(value) < len(shared):
                    value = shared[int(value)]
                if value:
                    cells.append(value)
            if cells:
                lines.append(" ; ".join(cells))
                size += len(lines[-1]) + 1
            if size >= limit:
                return "\n".join(lines)
    return "\n".join(lines)


def _pdf(path: Path, limit: int) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise UnreadableDocument("Ce PDF est protégé par un mot de passe.")
        text = ""
        for page in reader.pages[:MAX_PDF_PAGES]:
            text += (page.extract_text() or "") + "\n"
            if len(text) >= limit:
                break
    except UnreadableDocument:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, RecursionError, NotImplementedError) as exc:
        raise UnreadableDocument("Ce PDF est abîmé ou d'un format inconnu.") from exc
    if not text.strip():
        raise UnreadableDocument("Ce PDF ne contient que des images : Valko ne sait pas encore lire un document scanné.")
    return text


def _plain(path: Path, limit: int) -> str:
    with path.open("rb") as stream:
        data = stream.read(limit * 6 + 4)
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            # Only the end of the read may cut a character: elsewhere the file is not UTF-8.
            text = data.decode("utf-8-sig" if exc.start >= len(data) - 4 else "cp1252", errors="replace")
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        text = unescape(re.sub(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>", " ", text))
    elif suffix == ".rtf":
        text = re.sub(r"\\'([0-9a-fA-F]{2})", lambda match: bytes.fromhex(match.group(1)).decode("cp1252", "replace"), text)
        text = re.sub(r"\\par[d]?\b", "\n", text)
        text = re.sub(r"\{\\\*[^{}]*\}|\\[a-zA-Z]+-?\d* ?|[{}]", "", text)
    return text


def read_document(path: Path, *, limit: int = 60_000) -> str:
    """Return at most ``limit`` characters of the text of a document."""
    suffix = path.suffix.lower()
    if suffix not in DOCUMENT_SUFFIXES:
        raise UnreadableDocument(f"Valko ne sait pas lire les fichiers « {suffix or 'sans extension'} ».")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise UnreadableDocument("Ce document dépasse 40 Mo.")
    if suffix == ".pdf":
        text = _pdf(path, limit)
    elif suffix in TEXT_SUFFIXES:
        text = _plain(path, limit)
    else:
        try:
            with zipfile.ZipFile(path) as archive:
                if suffix == ".docx":
                    text = _paragraphs(_xml(archive, "word/document.xml"), ("p",), limit)
                elif suffix == ".odt":
                    text = _paragraphs(_xml(archive, "content.xml"), ("p", "h"), limit)
                elif suffix == ".pptx":
                    slides = _numbered(archive.namelist(), r"ppt/slides/slide(\d+)\.xml")
                    text = "\n\n".join(_paragraphs(_xml(archive, name), ("p",), limit) for name in slides)
                else:
                    text = _spreadsheet(archive, limit)
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError) as exc:
            raise UnreadableDocument("Ce document est abîmé ou protégé par un mot de passe.") from exc
    text = re.sub(r"[ \t\xa0]+", " ", text.replace("\r", "\n"))
    text = re.sub(r"\n\s*\n\s*", "\n\n", text).strip()
    if not text:
        raise UnreadableDocument("Ce document ne contient pas de texte.")
    return text[:limit]


__all__ = ["DOCUMENT_SUFFIXES", "UnreadableDocument", "read_document"]
