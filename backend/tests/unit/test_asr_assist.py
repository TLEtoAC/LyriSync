from pathlib import Path

import pytest

from karaoke.config import Settings
from karaoke.domain.types import Language
from karaoke.errors import KaraokeUserError
from karaoke.stages.asr_assist import transcribe_hindi

pytestmark = pytest.mark.unit


def test_asr_is_opt_in(tmp_path: Path) -> None:
    with pytest.raises(KaraokeUserError, match="disabled"):
        transcribe_hindi(tmp_path / "unused.wav", Language.HINDI, Settings(enable_asr_assist=False))


def test_asr_rejects_malayalam(tmp_path: Path) -> None:
    with pytest.raises(KaraokeUserError, match="available for Hindi"):
        transcribe_hindi(
            tmp_path / "unused.wav", Language.MALAYALAM, Settings(enable_asr_assist=True)
        )
