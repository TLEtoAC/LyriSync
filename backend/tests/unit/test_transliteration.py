from pathlib import Path

import pytest

from karaoke.domain.types import AlignedLine, AlignedWord, Language
from karaoke.stages.transliteration import romanize_lines, romanize_word

pytestmark = pytest.mark.unit


def test_romanization_golden_words() -> None:
    fixture = Path(__file__).parents[1] / "fixtures" / "romanization" / "golden.tsv"
    for row in fixture.read_text(encoding="utf-8").splitlines():
        language, original, expected = row.split("\t")
        assert romanize_word(original, Language(language)) == expected, original


def test_override_retains_source_identity_and_timing() -> None:
    word = AlignedWord("गीत", 1, 1.8, 0.6, 2, 0, is_flagged=True)
    result = romanize_lines([AlignedLine("गीत", 2, [word])], Language.HINDI, {(2, 0): "git"})
    display = result[0].words[0]
    assert display.final_text == "git"
    assert display.display_text == "geet"
    assert (display.start, display.end, display.line_index, display.word_index) == (1, 1.8, 2, 0)
    assert display.is_flagged
