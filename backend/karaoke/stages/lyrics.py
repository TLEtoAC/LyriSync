"""Parse UTF-8 original-script lyrics without splitting Indic graphemes."""

from __future__ import annotations

import unicodedata
from pathlib import Path

from karaoke.domain.scripts import Script, grapheme_split, normalize_text, scripts_in
from karaoke.domain.types import Language, LyricLine, LyricWord
from karaoke.errors import LyricsError

MAX_LYRIC_BYTES = 256 * 1024
MAX_WORDS = 10_000


def _words(line: str) -> list[str]:
    words: list[str] = []
    current: list[str] = []
    for cluster in grapheme_split(line):
        if cluster[0].isalnum() or (current and cluster in ("'", "’")):
            current.append(cluster)
        elif current:
            words.append("".join(current).rstrip("'’"))
            current.clear()
    if current:
        words.append("".join(current).rstrip("'’"))
    return words


def parse_lyrics(text: str, language: Language) -> list[LyricLine]:
    if len(text.encode("utf-8")) > MAX_LYRIC_BYTES:
        raise LyricsError("Lyrics exceed the 256 KiB text limit.")
    text = normalize_text(text.removeprefix("\ufeff"))
    if any(
        unicodedata.category(char) in {"Cc", "Cf"} and char not in "\t\r\n\u200c\u200d"
        for char in text
    ):
        raise LyricsError("Lyrics contain an unsupported control character.")

    expected = Script.LATIN if language == Language.ENGLISH else Script(language.value)
    seen = scripts_in(text)
    unexpected = {Script.MALAYALAM, Script.DEVANAGARI} - {expected}
    if expected not in seen or seen & unexpected:
        raise LyricsError(
            f"Lyrics must use the original script for language '{language.value}'.",
            hint="Latin words are allowed within otherwise original-script lyrics.",
        )

    lines: list[LyricLine] = []
    count = 0
    for line_index, raw_line in enumerate(text.splitlines()):
        line = raw_line.strip()
        words = _words(line)
        count += len(words)
        if count > MAX_WORDS:
            raise LyricsError(f"Lyrics exceed the {MAX_WORDS:,}-word limit.")
        indexed_words = [
            LyricWord(word, line_index, word_index, scripts_in(word) == {Script.LATIN})
            for word_index, word in enumerate(words)
        ]
        lines.append(LyricLine(line, line_index, indexed_words, is_blank=not indexed_words))
    return lines


def load_lyrics(path: Path, language: Language) -> list[LyricLine]:
    try:
        with path.open("rb") as source:
            raw = source.read(MAX_LYRIC_BYTES + 1)
        if len(raw) > MAX_LYRIC_BYTES:
            raise LyricsError("Lyrics exceed the 256 KiB text limit.")
        text = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise LyricsError("Lyrics must be saved as UTF-8 text.") from exc
    except OSError as exc:
        raise LyricsError("Could not open the lyrics file.") from exc
    return parse_lyrics(text, language)
