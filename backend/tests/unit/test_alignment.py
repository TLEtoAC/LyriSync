import pytest

from karaoke.config import Settings
from karaoke.domain.types import Language
from karaoke.errors import AlignmentError
from karaoke.stages.alignment import _attach_timings
from karaoke.stages.lyrics import parse_lyrics

pytestmark = pytest.mark.unit


def test_alignment_keeps_repeats_and_section_breaks() -> None:
    lines = parse_lyrics("आज आज\n\nगीत", Language.HINDI)
    result = _attach_timings(lines, [(0.1, 0.4, 0.9), (3, 4, 0.9), (5, 6, 0.5)], 7, Settings())
    assert [(word.text, word.word_index) for word in result[0].words] == [("आज", 0), ("आज", 1)]
    assert not result[0].words[0].is_flagged
    assert result[0].words[1].is_flagged
    assert result[1].is_blank
    assert result[2].words[0].line_index == 2
    assert result[2].words[0].is_flagged


@pytest.mark.parametrize("timing", [[], [(float("nan"), 0.4, 0.5)], [(0.1, 8, 0.9)]])
def test_alignment_rejects_missing_and_invalid_timings(
    timing: list[tuple[float, float, float]],
) -> None:
    with pytest.raises(AlignmentError):
        _attach_timings(parse_lyrics("आज", Language.HINDI), timing, 3, Settings())
