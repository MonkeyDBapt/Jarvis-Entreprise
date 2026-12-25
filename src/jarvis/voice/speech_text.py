"""Rewrite French figures and symbols the way they are said aloud.

The natural voice reads plain words well, but it skips or distorts "25,50 €" or "14 h 30".
"""

from __future__ import annotations

import re

_SPACES = "[ \u00a0\u202f]"
_MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
    "septembre", "octobre", "novembre", "décembre",
)
_UNITS = {
    "km/h": "kilomètres heure", "km": "kilomètres", "cm": "centimètres", "mm": "millimètres",
    "kg": "kilos", "Go": "gigaoctets", "Mo": "mégaoctets", "Ko": "kilooctets", "To": "téraoctets",
    "GHz": "gigahertz", "MHz": "mégahertz", "ms": "millisecondes", "min": "minutes",
}


def _date(match: re.Match[str]) -> str:
    day, month, year = int(match[1]), int(match[2]), match[3]
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return match[0]
    return f"{'premier' if day == 1 else day} {_MONTHS[month - 1]} {year}"


def _time(match: re.Match[str]) -> str:
    hour, minutes = int(match[1]), int(match[2] or 0)
    if hour > 24 or minutes > 59:
        return match[0]
    return f"{hour} heure{'s' if hour > 1 else ''}" + (f" {minutes}" if minutes else "")


def _price(match: re.Match[str]) -> str:
    amount, cents = match[1], (match[2] or "").ljust(2, "0")
    words = f"{amount} euro{'' if amount in {'0', '1'} else 's'}"
    return words + (f" {int(cents)}" if int(cents) else "")


def _thousands(match: re.Match[str]) -> str:
    # The voice stumbles on four digits or more read as one block, years aside.
    value = int(match[0])
    if value < 1000 or value >= 10**9 or 1900 <= value <= 2099 or match[0].startswith("0"):
        return match[0]
    millions, rest = divmod(value, 10**6)
    thousands, units = divmod(rest, 1000)
    parts = [f"{millions} million{'s' if millions > 1 else ''}"] if millions else []
    if thousands:
        parts.append("mille" if thousands == 1 else f"{thousands} mille")
    if units:
        parts.append(str(units))
    return " ".join(parts)


def spoken_french(text: str) -> str:
    """Return ``text`` with its figures, units and symbols spelled out in French."""
    text = text.replace("’", "'")
    # 1 250 is one number, not two.
    text = re.sub(rf"(?<![\d,.])\d{{1,3}}(?:{_SPACES}\d{{3}})+(?!\d)", lambda m: re.sub(_SPACES, "", m[0]), text)
    text = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", _date, text)
    text = re.sub(rf"\b(\d{{1,2}}){_SPACES}?h(?:{_SPACES}?(\d{{2}}))?\b", _time, text)
    text = re.sub(rf"\b(\d+)(?:,(\d{{1,2}}))?{_SPACES}?€", _price, text)
    text = re.sub(rf"{_SPACES}?°{_SPACES}?C\b|{_SPACES}?°(?!\w)", " degrés", text)
    text = re.sub(rf"{_SPACES}?%", " pour cent", text)
    names = "|".join(re.escape(unit) for unit in _UNITS)
    text = re.sub(rf"(\d){_SPACES}?({names})(?![\w/])", lambda m: f"{m[1]} {_UNITS[m[2]]}", text)
    text = re.sub(r"\b1er\b", "premier", text)
    text = re.sub(r"\b1(?:re|ère)\b", "première", text)
    text = re.sub(r"\b(\d+)(?:e|è|ème)\b", r"\1ième", text)
    # "0,05" keeps its zero; "1.1" is a version, said "un point un".
    text = re.sub(r"(\d),(\d)", r"\1 virgule \2", text)
    text = re.sub(r"(?<=\d)\.(?=\d)", " point ", text)
    text = re.sub(r"(?<!\w)-(?=\d)", "moins ", text)
    text = re.sub(r"(?<![\w.])\d{4,9}(?![\w.])|(?<![\w.])\d{4,9}(?=\.(?:\s|$))", _thousands, text)
    for symbol, word in (("&", "et"), ("=", "égale"), ("+", "plus"), ("→", ","), ("€", "euros")):
        text = text.replace(symbol, f" {word} ")
    return re.sub(rf"{_SPACES}+", " ", text).strip()


__all__ = ["spoken_french"]
