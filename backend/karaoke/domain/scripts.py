"""
karaoke/domain/scripts.py
-------------------------
Script detection, Unicode normalization, and grapheme utilities.

Responsibilities (Phase 3 will fill the implementations):
  - Detect whether a string is in Malayalam, Devanagari, or Latin script.
  - Apply NFC normalization and handle ZWJ / ZWNJ correctly for Malayalam.
  - Split text into grapheme clusters using Python `regex`'s \\X pattern.

This file is a STUB in Phase 0.  Real implementations arrive in Phase 3.
The function signatures and docstrings are final so other modules can import
and call them from Phase 3 onwards without interface changes.

Position in flow: called by stages/lyrics.py (Phase 3) before word splitting.

DO NOT:
  - Split a grapheme cluster (e.g. a Malayalam conjunct or chillu letter)
    when segmenting words.  Always use grapheme_split(), never str.split()
    or a codepoint-level slice, on Indic text.
  - Strip ZWJ (U+200D) or ZWNJ (U+200C) during normalization; they are
    semantically significant in Malayalam conjunct formation.

TODO(Phase 3): implement all functions below.
"""

from __future__ import annotations

from enum import Enum


class Script(str, Enum):
    """Script categories recognised by this module."""

    MALAYALAM = "ml"
    DEVANAGARI = "hi"
    LATIN = "latin"
    MIXED = "mixed"
    UNKNOWN = "unknown"


def normalize_text(text: str) -> str:
    """
    Apply NFC normalization to `text` without stripping ZWJ or ZWNJ.

    NFC (Canonical Decomposition followed by Canonical Composition) is the
    standard form for Indic scripts.  We deliberately do NOT strip ZWJ
    (U+200D) or ZWNJ (U+200C) because they affect conjunct formation in
    Malayalam and are semantically meaningful.

    TODO(Phase 3): implement.
    """
    raise NotImplementedError("TODO(Phase 3): normalize_text")


def detect_script(text: str) -> Script:
    """
    Detect the dominant script of `text`.

    Returns Script.MIXED if both Indic and Latin codepoints are significant.
    Returns Script.UNKNOWN if the text is empty or contains only punctuation
    and whitespace.

    Used by stages/lyrics.py to validate that the user's lyrics match the
    chosen language (e.g., error if `lang=ml` but text is Devanagari).

    TODO(Phase 3): implement.
    """
    raise NotImplementedError("TODO(Phase 3): detect_script")


def grapheme_split(text: str) -> list[str]:
    """
    Split `text` into a list of Unicode grapheme clusters using `regex`'s \\X.

    A grapheme cluster is the user-perceived character unit.  For Malayalam
    conjuncts like 'ക്ക' (k + virama + k) or chillu letters, this returns
    the whole cluster as one element, not individual codepoints.

    Why `regex` and not `re`: the standard `re` module does not support \\X
    (grapheme cluster boundary).  `regex` (PyPI: `regex`) does.

    TODO(Phase 3): implement using `import regex; regex.findall(r'\\X', text)`.
    """
    raise NotImplementedError("TODO(Phase 3): grapheme_split")
