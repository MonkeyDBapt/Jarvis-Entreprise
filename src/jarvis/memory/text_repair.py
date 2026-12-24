"""Repair of texts saved while UTF-8 was read as Windows-1252."""

from __future__ import annotations

import re

# Windows-1252 leaves five bytes undefined; Python decoders map them to C1 controls.
_BYTES = {
    bytes([value]).decode("cp1252", errors="ignore") or chr(value): value
    for value in range(0x80, 0x100)
}
_CONTINUATION = "".join(re.escape(character) for character, value in _BYTES.items() if value < 0xC0)
# Lead bytes of accents and ligatures (Â, Ã, Å), punctuation (â) and emoji (ð).
_BROKEN = re.compile(
    f"[ÂÃÅ][{_CONTINUATION}]|â[{_CONTINUATION}]{{2}}|ð[{_CONTINUATION}]{{3}}"
)


def _restore(match: re.Match[str]) -> str:
    try:
        return bytes(_BYTES[character] for character in match.group()).decode("utf-8")
    except UnicodeDecodeError:
        return match.group()


def repair_mojibake(text: str) -> str:
    """Restore broken sequences such as ``Ã©``; correct text is returned unchanged."""
    return _BROKEN.sub(_restore, text)


__all__ = ["repair_mojibake"]
