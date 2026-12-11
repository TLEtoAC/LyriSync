"""Produce Latin display words while keeping the original alignment intact."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from typing import cast

from indic_transliteration import sanscript

from karaoke.domain.scripts import Script, scripts_in
from karaoke.domain.types import AlignedLine, Language, RomanizedLine, RomanizedWord
from karaoke.errors import LyricsError

_CHILLUS = str.maketrans({"ൺ": "ണ്", "ൻ": "ന്", "ർ": "ര്", "ൽ": "ല്", "ൾ": "ള്", "ൿ": "ക്"})
_INDIC_LATIN = str.maketrans(
    {
        "ā": "aa",
        "ī": "ee",
        "ū": "oo",
        "ē": "e",
        "ō": "o",
        "ṃ": "m",
        "ṁ": "m",
        "ḥ": "h",
        "ṅ": "ng",
        "ñ": "nj",
        "ṇ": "n",
        "ṭ": "t",
        "ḍ": "d",
        "ḷ": "l",
        "ḻ": "l",
        "ṛ": "ri",
        "ṣ": "sh",
        "ś": "sh",
    }
)
_FINAL_HINDI_CONSONANT = re.compile(r"[\u0915-\u0939\u0958-\u095f]\u093c?$")
WordKey = tuple[int, int]


def romanize_word(text: str, language: Language) -> str:
    if language == Language.ENGLISH or Script(language.value) not in scripts_in(text):
        return text
    source = text.replace("\u200d", "").replace("\u200c", "")
    if language == Language.MALAYALAM:
        source = source.translate(_CHILLUS)
        native = sanscript.MALAYALAM
    else:
        native = sanscript.DEVANAGARI
    latin = cast(str, sanscript.transliterate(source, native, sanscript.IAST))
    if language == Language.HINDI and _FINAL_HINDI_CONSONANT.search(source):
        latin = latin.removesuffix("a")
    return latin.replace("l\u0324", "zh").translate(_INDIC_LATIN)


def romanize_lines(
    lines: list[AlignedLine], language: Language, overrides: Mapping[WordKey, str] | None = None
) -> list[RomanizedLine]:
    edits = dict(overrides or {})
    result = []
    for line in lines:
        words = []
        for word in line.words:
            override = edits.pop((word.line_index, word.word_index), None)
            if override is not None and (
                len(override) > 160 or any(c in override for c in "\r\n\x00")
            ):
                raise LyricsError(
                    "A display edit must be single-line text of at most 160 characters."
                )
            words.append(
                RomanizedWord(
                    word.text,
                    romanize_word(word.text, language),
                    override,
                    word.start,
                    word.end,
                    word.score,
                    word.line_index,
                    word.word_index,
                    word.is_flagged,
                )
            )
        result.append(RomanizedLine(line.line_index, words, line.is_blank))
    if edits:
        raise LyricsError(
            "A display edit refers to a word that is missing from the current lyrics."
        )
    return result


def apply_timing_edits(
    lines: list[RomanizedLine], edits: Mapping[WordKey, tuple[float, float]], duration: float
) -> list[RomanizedLine]:
    remaining = dict(edits)
    previous_end = 0.0
    revised = []
    for line in lines:
        words = []
        for word in line.words:
            start, end = remaining.pop((word.line_index, word.word_index), (word.start, word.end))
            if not 0 <= previous_end <= start < end <= duration:
                raise LyricsError(
                    f"Edited timings overlap or exceed the audio on line {line.line_index + 1}."
                )
            words.append(replace(word, start=start, end=end))
            previous_end = end
        revised.append(replace(line, words=words))
    if remaining:
        raise LyricsError("A timing edit refers to a word that is missing from the current lyrics.")
    return revised
