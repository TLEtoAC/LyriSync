import wave
from pathlib import Path

import pytest

from karaoke.config import Settings
from karaoke.errors import MediaError
from karaoke.stages.media import validate_media, wav_duration

pytestmark = pytest.mark.edge_case


def test_wav_duration_checks_the_last_frame(tmp_path: Path) -> None:
    path = tmp_path / "audio.wav"
    with wave.open(str(path), "wb") as audio:
        audio.setparams((2, 2, 44100, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(4410 * 4))
    assert wav_duration(path) == 0.1
    path.write_bytes(path.read_bytes()[:-4])
    with pytest.raises(ValueError, match="incomplete"):
        wav_duration(path)


def test_oversized_file_rejected_before_probe(tmp_path: Path) -> None:
    path = tmp_path / "oversized.wav"
    with path.open("wb") as audio:
        audio.truncate(1024 * 1024 + 1)
    with pytest.raises(MediaError, match="size limit"):
        validate_media(path, Settings(max_upload_size_mb=1))
