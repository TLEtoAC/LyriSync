"""Unicode normalization and script detection for the supported lyric languages."""

from __future__ import annotations

import unicodedata
from enum import Enum
from typing import cast

import regex


class Script(str, Enum):
    MALAYALAM = "ml"
    DEVANAGARI = "hi"
    LATIN = "latin"
    MIXED = "mixed"
    UNKNOWN = "unknown"


_GRAPHEME = regex.compile(r"\X")
_SCRIPTS = {
    Script.MALAYALAM: regex.compile(r"[\p{Letter}&&\p{Script=Malayalam}]", regex.V1),
    Script.DEVANAGARI: regex.compile(r"[\p{Letter}&&\p{Script=Devanagari}]", regex.V1),
    Script.LATIN: regex.compile(r"[\p{Letter}&&\p{Script=Latin}]", regex.V1),
}


def normalize_text(text: str) -> str:
    """Apply NFC while preserving the Indic joiners ZWJ and ZWNJ."""
    return unicodedata.normalize("NFC", text)


def scripts_in(text: str) -> set[Script]:
    return {script for script, pattern in _SCRIPTS.items() if pattern.search(text)}


def detect_script(text: str) -> Script:
    scripts = scripts_in(text)
    if len(scripts) > 1:
        return Script.MIXED
    return next(iter(scripts), Script.UNKNOWN)


def grapheme_split(text: str) -> list[str]:
    return cast(list[str], _GRAPHEME.findall(text))
