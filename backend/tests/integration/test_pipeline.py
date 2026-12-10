"""Exercise the CLI pipeline, real video rendering, and selective resume."""

import json
import shutil
import subprocess
from pathlib import Path
from uuid import UUID

import pytest
from typer.testing import CliRunner

from karaoke.cli import app
from karaoke.config import get_settings
from karaoke.domain.types import Language
from karaoke.pipeline import run_pipeline

pytestmark = pytest.mark.integration


def _font(tmp_path: Path) -> str:
    if any(
        shutil.which(command) is None for command in ("ffmpeg", "ffprobe", "fc-match", "fc-scan")
    ):
        pytest.skip("FFmpeg and fontconfig are required")
    filters = subprocess.check_output(["ffmpeg", "-hide_banner", "-filters"], text=True)
    if not any(line.split()[1:2] == ["ass"] for line in filters.splitlines()):
        pytest.skip("FFmpeg build with libass is required")
    source = Path(subprocess.check_output(["fc-match", "-f", "%{file}"], text=True))
    if not source.is_file():
        pytest.skip("An installed font is required")
    tmp_path.mkdir()
    shutil.copyfile(source, tmp_path / source.name)
    return subprocess.check_output(["fc-scan", "-f", "%{family}", str(source)], text=True).split(
        ","
    )[0]


def _yellow_pixels(path: Path, second: str) -> int:
    frame = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            second,
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
    )
    assert frame
    return sum(
        r > 180 and g > 160 and b < 100
        for r, g, b in zip(frame[::3], frame[1::3], frame[2::3], strict=True)
    )


def test_cli_renders_highlighting_and_resumes_after_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    family = _font(tmp_path / "test fonts")
    env = {
        "KARAOKE_FONTS_DIR": str(tmp_path / "test fonts"),
        "KARAOKE_KARAOKE_FONT_NAME": family,
        "KARAOKE_JOBS_DIR": str(tmp_path / "jobs"),
        "KARAOKE_FAST_FAKE_MODE": "true",
        "KARAOKE_OUTPUT_VIDEO_RESOLUTION": "640x360",
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        media = tmp_path / "track.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=3",
                str(media),
            ],
            check=True,
        )
        lyrics = tmp_path / "lyrics.txt"
        lyrics.write_text("आज गीत", encoding="utf-8")
        output = tmp_path / "rendered file.mp4"
        invocation = CliRunner().invoke(
            app, ["run", str(media), str(lyrics), "--lang", "hi", "-o", str(output)]
        )
        assert invocation.exit_code == 0, invocation.output
        assert _yellow_pixels(output, "0.4") < _yellow_pixels(output, "1.35")
        assert _yellow_pixels(output, "1.35") < _yellow_pixels(output, "2.6")

        job_id = UUID(invocation.output.splitlines()[0].removeprefix("Job "))
        job = tmp_path / "jobs" / str(job_id)
        initial = json.loads((job / "state.json").read_text())
        assert initial["status"] == "done"
        assert initial["progress"] == 1
        assert len(initial["stages_completed"]) == 7
        stems = [
            (job / name).stat().st_mtime_ns
            for name in ("vocals.wav", "instrumental.wav", "alignment.json")
        ]
        render = run_pipeline(
            job,
            media,
            lyrics,
            Language.HINDI,
            overrides={(0, 0): "aaj!"},
            timing_overrides={(0, 0): (0.5, 1.2)},
        )
        assert _yellow_pixels(render, "0.2") == 0
        assert _yellow_pixels(render, "0.9") > 0
        assert stems == [
            (job / name).stat().st_mtime_ns
            for name in ("vocals.wav", "instrumental.wav", "alignment.json")
        ]
        assert "aaj!" in (job / "karaoke.ass").read_text()
        render.write_bytes(b"partial")
        rebuilt = run_pipeline(
            job,
            media,
            lyrics,
            Language.HINDI,
            overrides={(0, 0): "aaj!"},
            timing_overrides={(0, 0): (0.5, 1.2)},
        )
        assert rebuilt.stat().st_size > 7
    finally:
        get_settings.cache_clear()
