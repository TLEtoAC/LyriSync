"""Burn the ASS track into a broadly playable MP4 with FFmpeg and libass."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from karaoke.config import Settings
from karaoke.errors import FontCheckError, RenderError
from karaoke.jobs.store import atomic_output
from karaoke.stages.media import LOCAL_MEDIA, run_media_tool, wav_duration


def configured_fonts(settings: Settings) -> list[Path]:
    folder = settings.fonts_dir.resolve()
    candidates = sorted(
        path
        for path in folder.glob("*")
        if path.is_file() and path.suffix.lower() in {".ttf", ".otf", ".ttc"}
    )
    if not candidates:
        raise FontCheckError(settings.karaoke_font_name, str(folder))
    try:
        entries = run_media_tool(
            ["fc-scan", "--format", "%{file}\t%{family}\n", *(str(path) for path in candidates)],
            timeout=settings.media_probe_timeout_seconds,
        ).decode(errors="replace")
        selected = set()
        for entry in entries.splitlines():
            filename, _, families = entry.rpartition("\t")
            if settings.karaoke_font_name.casefold() in {
                family.strip().casefold() for family in families.split(",")
            }:
                selected.add(Path(filename))
        matches = [path for path in candidates if path in selected]
        if matches:
            return matches
    except FileNotFoundError as exc:
        raise RenderError("Install fontconfig to verify the configured subtitle font.") from exc
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise RenderError(f"Could not inspect the configured fonts: {exc}") from exc
    raise FontCheckError(settings.karaoke_font_name, str(folder))


def check_render_environment(settings: Settings) -> list[Path]:
    for binary in ("ffmpeg", "ffprobe"):
        if shutil.which(binary) is None:
            raise RenderError(f"Install {binary} and add it to PATH.")
    try:
        filters = run_media_tool(
            ["ffmpeg", "-hide_banner", "-filters"], timeout=settings.media_probe_timeout_seconds
        ).decode(errors="replace")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise RenderError(f"Could not inspect FFmpeg filters: {exc}") from exc
    if not any(line.split()[1:2] == ["ass"] for line in filters.splitlines()):
        raise RenderError("This FFmpeg build is missing the libass subtitle filter.")
    return configured_fonts(settings)


def render_video(
    subtitles: Path,
    instrumental: Path,
    vocals: Path,
    destination: Path,
    guide_vocal: float,
    settings: Settings,
    fonts: list[Path],
    *,
    cancel_check: Callable[[], None] | None = None,
) -> None:
    duration = wav_duration(instrumental)
    with TemporaryDirectory(prefix=".render-", dir=destination.parent) as directory:
        work = Path(directory)
        shutil.copyfile(subtitles, work / "karaoke.ass")
        font_dir = work / "fonts"
        font_dir.mkdir()
        for index, path in enumerate(fonts):
            shutil.copyfile(path, font_dir / f"{index}{path.suffix}")

        command = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x15131d:s={settings.output_video_resolution}:r=30",
            *LOCAL_MEDIA,
            "-i",
            str(instrumental.resolve()),
        ]
        if guide_vocal:
            command += [
                *LOCAL_MEDIA,
                "-i",
                str(vocals.resolve()),
                "-filter_complex",
                f"[1:a][2:a]amix=inputs=2:duration=first:weights=1 {guide_vocal:.6f}:normalize=0,"
                "alimiter=limit=0.98:level=0:latency=1[mix]",
                "-map",
                "[mix]",
            ]
        else:
            command += ["-map", "1:a:0"]
        command += [
            "-map",
            "0:v:0",
            "-vf",
            "ass=filename=karaoke.ass:fontsdir=fonts",
            "-c:v",
            settings.output_video_codec,
            "-c:a",
            settings.output_audio_codec,
            "-pix_fmt",
            settings.output_pixel_format,
            "-t",
            f"{duration:.6f}",
            "-movflags",
            "+faststart",
            "-map_metadata",
            "-1",
            "-y",
        ]
        try:
            with atomic_output(destination) as temporary:
                run_media_tool(
                    [*command, str(temporary.resolve())],
                    timeout=settings.render_timeout_seconds,
                    cwd=work,
                    cancel_check=cancel_check,
                )
                streams = json.loads(
                    run_media_tool(
                        [
                            "ffprobe",
                            "-v",
                            "error",
                            *LOCAL_MEDIA,
                            "-show_entries",
                            "stream=codec_type,codec_name,width,height",
                            "-of",
                            "json",
                            str(temporary.resolve()),
                        ],
                        timeout=settings.media_probe_timeout_seconds,
                        cancel_check=cancel_check,
                    )
                )["streams"]
                width, height = settings.video_dimensions
                if not any(
                    s.get("codec_name") == "h264"
                    and s.get("width") == width
                    and s.get("height") == height
                    for s in streams
                ) or not any(s.get("codec_name") == "aac" for s in streams):
                    raise ValueError(
                        "The output does not contain the expected H.264 and AAC streams."
                    )
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            raise RenderError(f"FFmpeg could not render the karaoke video: {exc}") from exc
