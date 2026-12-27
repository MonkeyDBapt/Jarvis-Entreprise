"""Find, read and tidy the files of the folders the owner opened to Valko."""

from __future__ import annotations

import os
import re
import stat
import time
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from .documents import DOCUMENT_SUFFIXES, UnreadableDocument, read_document

MAX_SCANNED = 60_000
SCAN_SECONDS = 8.0
CONTENT_SECONDS = 12.0
MAX_CONTENT_BYTES = 5_000_000
MAX_MOVES = 500
# A file written a moment ago may still be downloading.
SETTLED_SECONDS = 120
SKIPPED_FOLDERS = frozenset(("node_modules", "__pycache__", "$recycle.bin", "appdata"))
UNFINISHED = frozenset((".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"))
# Windows marks files that only exist online: opening one would download it.
_ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000
_HIDDEN = 0x2 | 0x4

CATEGORIES: tuple[tuple[str, frozenset[str]], ...] = (
    ("Images", frozenset(".jpg .jpeg .png .gif .webp .bmp .heic .tif .tiff .svg .ico".split())),
    ("Vidéos", frozenset(".mp4 .mov .avi .mkv .webm .wmv .m4v .mpg".split())),
    ("Musique et sons", frozenset(".mp3 .wav .flac .m4a .ogg .aac .wma".split())),
    ("Textes et PDF", frozenset(".pdf .doc .docx .odt .rtf .txt .md .epub".split())),
    ("Tableaux", frozenset(".xls .xlsx .xlsm .ods .csv".split())),
    ("Présentations", frozenset(".ppt .pptx .odp .key".split())),
    ("Archives", frozenset(".zip .rar .7z .tar .gz .iso".split())),
    ("Installateurs", frozenset(".exe .msi .msix .apk .dmg".split())),
)
PAPERS, CAPTURES = "Papiers et factures", "Captures d'écran"
_TIDY_FOLDERS = frozenset((*(label for label, _ in CATEGORIES), PAPERS, CAPTURES))
_PAPERS = re.compile(r"\b(factures?|invoices?|devis|quittances?|releves?|bulletins?|avis|impots?|attestations?|contrats?|rib|recus?)\b")
_CAPTURES = re.compile(r"\b(captures?|screenshots?|screen shot)\b")
_STOP_WORDS = frozenset(
    "le la les un une des du de d l mon ma mes ton ta tes son sa ses ce cet cette ces et ou au aux a en sur dans pour par "
    "qui que quoi est sont fichier fichiers document documents dossier photo photos image images pdf moi avec the of".split()
)


def plain(text: str) -> str:
    """Lower-case text without accents, where every separator is a space."""
    letters = "".join(
        letter for letter in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(letter)
    )
    return " ".join(re.findall(r"[^\W_]+", letters))


def words(text: str) -> list[str]:
    return [word for word in dict.fromkeys(plain(text).split()) if word not in _STOP_WORDS and len(word) > 1]


@dataclass(frozen=True, slots=True)
class FoundFile:
    path: Path
    size: int
    modified: float


def standard_folders() -> list[tuple[str, Path]]:
    """Personal folders of this computer, including those moved into OneDrive."""
    home = Path.home()
    found = []
    for label, names in (
        ("Téléchargements", ("Downloads", "Téléchargements")),
        ("Bureau", ("Desktop", "Bureau")),
        ("Documents", ("Documents",)),
        ("Images", ("Pictures", "Images")),
    ):
        for name in names:
            candidates = [Path(base, name) for base in (os.environ.get("OneDrive"), home) if base]
            existing = next((path for path in candidates if path.is_dir()), None)
            if existing is not None:
                found.append((label, existing.resolve()))
                break
    return found


def check_folder(value: object) -> Path:
    """Validate a folder the owner wants to open: precise enough, and never a system one."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Indiquez le chemin complet d'un dossier.")
    path = Path(value.strip().strip('"')).expanduser()
    if not path.is_absolute():
        raise ValueError("Indiquez le chemin complet, par exemple C:\\Users\\Prenom\\Documents.")
    try:
        path = path.resolve(strict=True)
    except OSError as exc:
        raise ValueError("Ce dossier n'existe pas.") from exc
    if not path.is_dir():
        raise ValueError("Ce chemin n'est pas un dossier.")
    home = Path.home().resolve()
    if path == Path(path.anchor) or path == home or path in home.parents:
        raise ValueError("Ce dossier est trop large. Choisissez un dossier précis, par exemple Documents.")
    for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA"):
        system = os.environ.get(name)
        if system and path.is_relative_to(Path(system).resolve()):
            raise ValueError("Ce dossier appartient au système ou aux programmes : Valko n'y touche pas.")
    if any(part.startswith(".") for part in path.parts[1:]):
        raise ValueError("Ce dossier est caché : il contient souvent des réglages ou des clés.")
    return path


def _attributes(info: os.stat_result) -> int:
    return getattr(info, "st_file_attributes", 0)


def _is_plain_file(name: str, info: os.stat_result) -> bool:
    return stat.S_ISREG(info.st_mode) and not name.startswith((".", "~$")) and not _attributes(info) & _HIDDEN


class FileLibrary:
    """Everything stays inside ``roots``; nothing is ever deleted or overwritten."""

    def __init__(self, roots: Iterable[Path]) -> None:
        self.roots = [root for root in (Path(item) for item in roots) if root.is_dir()]

    def _walk(self) -> Iterator[FoundFile]:
        deadline = time.monotonic() + SCAN_SECONDS
        count = 0
        seen: set[Path] = set()
        for root in self.roots:
            for folder, names, files in os.walk(root):
                here = Path(folder)
                if here in seen:
                    names[:] = []
                    continue
                seen.add(here)
                names[:] = [
                    name for name in names
                    if not name.startswith(".") and name.casefold() not in SKIPPED_FOLDERS
                    and not os.path.islink(os.path.join(folder, name))
                ]
                for name in files:
                    count += 1
                    if count > MAX_SCANNED or time.monotonic() > deadline:
                        return
                    path = here / name
                    try:
                        info = path.lstat()
                    except OSError:
                        continue
                    if _is_plain_file(name, info):
                        yield FoundFile(path, info.st_size, info.st_mtime)

    def find(self, query: str, *, limit: int = 8, content: bool = True) -> list[FoundFile]:
        """Best matches first: by name, then, when no name fits, by what the documents say."""
        wanted = words(query)
        if not wanted:
            return []
        files = list(self._walk())
        scored = []
        for item in files:
            name = plain(item.path.name)
            folder = plain(item.path.parent.name)
            tokens = name.split()
            score = sum(3 if word in tokens else 2 if word in name else 1 if word in folder else 0 for word in wanted)
            if sum(1 for word in wanted if word in name or word in folder) * 2 >= len(wanted) and any(w in name for w in wanted):
                scored.append((score, item.modified, item))
        if scored or not content:
            scored.sort(key=lambda entry: entry[:2], reverse=True)
            return [item for _, _, item in scored[:limit]]
        deadline = time.monotonic() + CONTENT_SECONDS
        for item in sorted(files, key=lambda entry: entry.modified, reverse=True):
            if time.monotonic() > deadline:
                break
            if item.path.suffix.lower() not in DOCUMENT_SUFFIXES or item.size > MAX_CONTENT_BYTES:
                continue
            try:
                if _attributes(item.path.lstat()) & _ONLINE_ONLY:
                    continue
                text = plain(read_document(item.path, limit=20_000))
            except (OSError, UnreadableDocument):
                continue
            if all(word in text for word in wanted):
                scored.append((sum(text.count(word) for word in wanted), item.modified, item))
        scored.sort(key=lambda entry: entry[:2], reverse=True)
        return [item for _, _, item in scored[:limit]]

    def largest(self, *, limit: int = 10) -> list[FoundFile]:
        return sorted(self._walk(), key=lambda item: item.size, reverse=True)[:limit]

    def recent(self, *, limit: int = 10) -> list[FoundFile]:
        return sorted(self._walk(), key=lambda item: item.modified, reverse=True)[:limit]

    def read(self, path: Path, *, limit: int) -> str:
        resolved = path.resolve(strict=True)
        if not any(resolved.is_relative_to(root) for root in self.roots):
            raise PermissionError("Ce fichier est hors des dossiers ouverts à Valko.")
        return read_document(resolved, limit=limit)


def category_of(name: str) -> str | None:
    """Folder where a file belongs, or None when Valko cannot tell and leaves it."""
    suffix = Path(name).suffix.lower()
    stem = plain(Path(name).stem)
    kind = next((label for label, suffixes in CATEGORIES if suffix in suffixes), None)
    if kind in {"Textes et PDF", "Tableaux", "Images"} and _PAPERS.search(stem):
        return PAPERS
    if kind == "Images" and _CAPTURES.search(stem):
        return CAPTURES
    return kind


def plan_tidy(root: Path, *, now: float | None = None) -> list[dict[str, object]]:
    """List the moves that would tidy a folder. Only loose files move, never a subfolder."""
    current = time.time() if now is None else now
    moves: list[dict[str, object]] = []
    with os.scandir(root) as entries:
        for entry in sorted(entries, key=lambda item: item.name.casefold()):
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if not _is_plain_file(entry.name, info) or Path(entry.name).suffix.lower() in UNFINISHED:
                continue
            category = category_of(entry.name)
            if category is None or abs(current - info.st_mtime) < SETTLED_SECONDS:
                continue
            moves.append({
                "name": entry.name, "folder": category, "size": info.st_size, "modified": info.st_mtime_ns,
            })
            if len(moves) >= MAX_MOVES:
                break
    return moves


def _free_name(folder: Path, name: str) -> Path:
    target = folder / name
    number = 2
    while os.path.lexists(target):
        target = folder / f"{Path(name).stem} ({number}){Path(name).suffix}"
        number += 1
    return target


def _move(source: Path, target: Path) -> None:
    """Rename without ever replacing: ``os.rename`` overwrites on Linux and macOS."""
    if os.name == "nt":
        os.rename(source, target)
        return
    os.link(source, target, follow_symlinks=False)
    os.unlink(source)


def apply_tidy(root: Path, moves: list[dict[str, object]]) -> tuple[list[dict[str, str]], list[str]]:
    """Move the files of a plan that did not change since. Return what moved and what did not."""
    done: list[dict[str, str]] = []
    skipped: list[str] = []
    for move in moves:
        name, category = str(move["name"]), str(move["folder"])
        source, folder = root / name, root / category
        try:
            info = source.lstat()
            if (
                Path(name).name != name or category not in _TIDY_FOLDERS
                or not stat.S_ISREG(info.st_mode)
                or info.st_size != move["size"] or info.st_mtime_ns != move["modified"]
                or folder.is_symlink()
            ):
                skipped.append(name)
                continue
            folder.mkdir(exist_ok=True)
            target = _free_name(folder, name)
            _move(source, target)
        except OSError:  # Open in another program, removed, or read-only.
            skipped.append(name)
            continue
        done.append({"from": name, "to": f"{category}/{target.name}"})
    return done, skipped


def undo_tidy(root: Path, done: list[dict[str, str]]) -> tuple[int, list[str]]:
    """Put the moved files back where they were, unless their place was taken."""
    restored, missing = 0, []
    folders = set()
    for move in reversed(done):
        moved, original = root / move["to"], root / move["from"]
        folders.add(moved.parent)
        try:
            if os.path.lexists(original) or moved.is_symlink() or not moved.is_file():
                raise FileNotFoundError(moved)
            _move(moved, original)
            restored += 1
        except OSError:
            missing.append(move["from"])
    for folder in folders:
        try:
            folder.rmdir()  # Only succeeds on an empty folder.
        except OSError:
            pass
    return restored, missing


__all__ = [
    "FileLibrary", "FoundFile", "apply_tidy", "category_of", "check_folder", "plain", "plan_tidy",
    "standard_folders", "undo_tidy", "words",
]
