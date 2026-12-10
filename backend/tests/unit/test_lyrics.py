import pytest

from karaoke.domain.scripts import Script, detect_script, grapheme_split, normalize_text
from karaoke.domain.types import Language
from karaoke.errors import LyricsError
from karaoke.stages.lyrics import parse_lyrics

pytestmark = pytest.mark.unit


def test_grapheme_safe_lines_and_stable_word_ids() -> None:
    source = "നമസ്കാരം, ക്ക cafe\u0301!\r\n\r\nന്\u200d നമസ്കാരം"
    first, blank, last = parse_lyrics(source, Language.MALAYALAM)
    assert [word.text for word in first.words] == ["നമസ്കാരം", "ക്ക", "café"]
    assert first.words[-1].is_latin
    assert grapheme_split(first.words[1].text) == ["ക്ക"]
    assert blank.is_blank
    assert [(word.line_index, word.word_index) for word in last.words] == [(2, 0), (2, 1)]
    assert last.words[0].text.endswith("\u200d")
    assert normalize_text("ക്\u200c") == "ക്\u200c"


def test_devanagari_and_mixed_script() -> None:
    assert detect_script("नमस्ते") == Script.DEVANAGARI
    assert detect_script("नमस्ते hello") == Script.MIXED
    assert detect_script(".. 123 ..") == Script.UNKNOWN
    assert [word.text for word in parse_lyrics("आज, don't।", Language.HINDI)[0].words] == [
        "आज",
        "don't",
    ]


@pytest.mark.parametrize("text", ["hello", "നമസ്കാരം", "नमस्ते നമസ്കാരം", "नमस्ते\x00", ""])
def test_rejects_wrong_script_and_controls(text: str) -> None:
    with pytest.raises(LyricsError):
        parse_lyrics(text, Language.HINDI)
