"""
tests/unit/test_domain_types.py
--------------------------------
Unit tests for karaoke/domain/types.py.

Tests:
  - Language.to_iso639_3() returns the correct three-letter codes.
  - RomanizedWord.final_text uses override_text when set, display_text otherwise.
  - RomanizedLine.display_text joins words correctly.
  - RomanizedLine.start and .end read from words correctly.

Marked: unit.
"""

from __future__ import annotations

import pytest

from karaoke.domain.types import Language, RomanizedLine, RomanizedWord


def _make_word(
    source: str,
    display: str,
    override: str | None,
    start: float,
    end: float,
    line_index: int = 0,
    word_index: int = 0,
) -> RomanizedWord:
    return RomanizedWord(
        source_text=source,
        display_text=display,
        override_text=override,
        start=start,
        end=end,
        score=0.9,
        line_index=line_index,
        word_index=word_index,
    )


@pytest.mark.unit
class TestLanguageIso639_3:
    def test_malayalam(self) -> None:
        assert Language.MALAYALAM.to_iso639_3() == "mal"

    def test_hindi(self) -> None:
        assert Language.HINDI.to_iso639_3() == "hin"


@pytest.mark.unit
class TestRomanizedWordFinalText:
    def test_no_override_uses_display(self) -> None:
        w = _make_word("തുമ്പി", "thumpi", None, 1.0, 2.0)
        assert w.final_text == "thumpi"

    def test_override_wins(self) -> None:
        w = _make_word("തുമ്പി", "thumpi", "thumbi", 1.0, 2.0)
        assert w.final_text == "thumbi"

    def test_empty_override_string_wins_over_display(self) -> None:
        # An empty string is a valid override (e.g. user deliberately blanks a word).
        w = _make_word("x", "display", "", 1.0, 2.0)
        assert w.final_text == ""


@pytest.mark.unit
class TestRomanizedLine:
    def _make_line(self) -> RomanizedLine:
        return RomanizedLine(
            line_index=0,
            words=[
                _make_word("तुम", "tum", None, 12.4, 12.95, word_index=0),
                _make_word("ही", "hi", None, 12.95, 13.6, word_index=1),
                _make_word("हो", "ho", None, 13.6, 14.8, word_index=2),
            ],
        )

    def test_display_text_space_joined(self) -> None:
        line = self._make_line()
        assert line.display_text == "tum hi ho"

    def test_start_from_first_word(self) -> None:
        line = self._make_line()
        assert line.start == pytest.approx(12.4)

    def test_end_from_last_word(self) -> None:
        line = self._make_line()
        assert line.end == pytest.approx(14.8)

    def test_empty_line_start_end(self) -> None:
        line = RomanizedLine(line_index=0, words=[])
        assert line.start == 0.0
        assert line.end == 0.0

    def test_display_text_with_override(self) -> None:
        line = RomanizedLine(
            line_index=0,
            words=[
                _make_word("तुम", "tum", "toom", 12.4, 12.95, word_index=0),
                _make_word("ही", "hi", None, 12.95, 13.6, word_index=1),
            ],
        )
        assert line.display_text == "toom hi"
