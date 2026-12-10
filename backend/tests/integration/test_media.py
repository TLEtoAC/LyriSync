"""Real FFmpeg validation of local media and atomic extraction."""

import shutil
import subprocess
from pathlib import Path

import pytest

from karaoke.config import Settings
from karaoke.errors import MediaError
from karaoke.stages.media import extract_audio, wav_duration

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg is required"
    ),
]


@pytest.mark.parametrize("extension", ["mp3", "m4a", "mp4", "wav"])
def test_extract_audio_formats(tmp_path: Path, extension: str) -> None:
    source = tmp_path / f"audio with spaces.{extension}"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=0.3:sample_rate=16000",
            str(source),
        ],
        check=True,
    )
    output = tmp_path / "audio.wav"
    assert 0.25 < extract_audio(source, output, Settings(_env_file=None)) < 0.4
    assert wav_duration(output) > 0


def test_failed_decode_does_not_replace_existing_wav(tmp_path: Path) -> None:
    source = tmp_path / "bad.mp3"
    source.write_bytes(b"invalid")
    destination = tmp_path / "audio.wav"
    destination.write_bytes(b"existing output")
    with pytest.raises(MediaError):
        extract_audio(source, destination, Settings(_env_file=None))
    assert destination.read_bytes() == b"existing output"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["audio.wav", "bad.mp3"]


def test_decode_rejects_audio_over_duration_cap(tmp_path: Path) -> None:
    source = tmp_path / "too-long.wav"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(source)],
        check=True,
    )
    with pytest.raises(MediaError, match="duration limit"):
        extract_audio(source, tmp_path / "audio.wav", Settings(max_audio_duration_seconds=1))
    assert not (tmp_path / "audio.wav").exists()
