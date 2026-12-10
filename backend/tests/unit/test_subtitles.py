import re

import pytest

from karaoke.config import Settings
from karaoke.domain.types import RomanizedLine, RomanizedWord
from karaoke.stages.subtitles import build_ass

pytestmark = pytest.mark.unit


def _word(text: str, start: float, end: float, index: int = 0) -> RomanizedWord:
    return RomanizedWord(text, text, None, start, end, 0.9, 0, index)


def test_kf_no_drift() -> None:
    words = [
        _word("syllable", 2 + index * 0.117, 2.079 + index * 0.117, index) for index in range(60)
    ]
    ass = build_ass([RomanizedLine(0, words)], 10, Settings())
    tags = re.findall(r"\\kt(\d+)\\kf(\d+)", ass)
    assert len(tags) == len(words)
    for word, (onset, length) in zip(words, tags, strict=True):
        assert int(onset) + 100 == round(word.start * 100)
        assert int(onset) + int(length) + 100 == round(word.end * 100)


def test_ass_gaps_line_boundaries_and_literal_text() -> None:
    ass = build_ass(
        [
            RomanizedLine(0, [_word(r"{\pos(5,5)}", 2, 2.5), _word("world", 3, 3.4, 1)]),
            RomanizedLine(1, [_word("next", 3.8, 4)]),
        ],
        4.1,
        Settings(),
    )
    events = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert events[0].startswith("Dialogue: 0,0:00:01.00,0:00:03.40,")
    assert r"{\kt100\kf50}" in events[0]
    assert r"{\kt200\kf40}world" in events[0]
    assert r"{\pos(5,5)}" not in events[0]
    assert events[1].startswith("Dialogue: 0,0:00:03.40,0:00:04.10,")
