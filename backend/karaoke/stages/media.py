"""Validate local media and decode its first audio stream to stereo PCM WAV."""

from __future__ import annotations

import json
import math
import stat
import subprocess
import tempfile
import wave
from pathlib import Path

from karaoke.config import Settings
from karaoke.errors import MediaError
from karaoke.jobs.store import atomic_output

SAMPLE_RATE = 44_100
CHANNELS = 2
# Self-contained containers supported by the media stage.
LOCAL_MEDIA = (
    "-protocol_whitelist",
    "file",
    "-format_whitelist",
    "aac,aiff,flac,matroska,mov,mp3,ogg,wav",
    "-max_streams",
    "64",
)


def run_media_tool(arguments: list[str], *, timeout: float, cwd: Path | None = None) -> bytes:
    """Run a media command and retain only a short diagnostic on failure."""
    with tempfile.TemporaryFile() as diagnostics:
        result = subprocess.run(
            arguments,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=diagnostics,
            timeout=timeout,
            cwd=cwd,
            check=False,
        )
        if result.returncode:
            diagnostics.seek(max(0, diagnostics.tell() - 4096))
            message = diagnostics.read().decode("utf-8", errors="replace").strip()
            raise ValueError(message or f"{arguments[0]} exited with code {result.returncode}.")
    return result.stdout


def wav_duration(path: Path) -> float:
    """Verify that the complete data chunk is present and return its duration."""
    with wave.open(str(path), "rb") as audio:
        frames = audio.getnframes()
        if (
            audio.getframerate() != SAMPLE_RATE
            or audio.getnchannels() != CHANNELS
            or audio.getsampwidth() != 2
            or frames == 0
        ):
            raise ValueError("Expected a non-empty 44.1 kHz stereo PCM WAV.")
        audio.setpos(frames - 1)
        if len(audio.readframes(1)) != CHANNELS * 2:
            raise ValueError("The WAV audio data is incomplete.")
    return frames / SAMPLE_RATE


def validate_media(source: Path, settings: Settings) -> Path:
    try:
        source = source.resolve(strict=True)
        info = source.stat()
    except (OSError, RuntimeError) as exc:
        raise MediaError("Could not open the input media file.") from exc
    if not stat.S_ISREG(info.st_mode) or not info.st_size:
        raise MediaError("Input media must be a non-empty regular file.")
    if info.st_size > settings.max_upload_size_mb * 1024 * 1024:
        raise MediaError(f"Input media exceeds the {settings.max_upload_size_mb} MiB size limit.")
    return source


def extract_audio(source: Path, destination: Path, settings: Settings) -> float:
    source = validate_media(source, settings)
    maximum = settings.max_audio_duration_seconds
    limit_error = MediaError(f"Input audio exceeds the {maximum}-second duration limit.")

    try:
        probe = json.loads(
            run_media_tool(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    *LOCAL_MEDIA,
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=duration",
                    "-of",
                    "json",
                    "-i",
                    str(source),
                ],
                timeout=settings.media_probe_timeout_seconds,
            )
        )
        if not probe.get("streams"):
            raise MediaError("Input media has no audio track.")
        metadata_duration = probe["streams"][0].get("duration")
        if metadata_duration not in (None, "N/A"):
            seconds = float(metadata_duration)
            if math.isfinite(seconds) and seconds > maximum:
                raise limit_error

        with atomic_output(destination) as temporary:
            run_media_tool(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-xerror",
                    *LOCAL_MEDIA,
                    "-i",
                    str(source),
                    "-map",
                    "0:a:0",
                    "-map_metadata",
                    "-1",
                    "-vn",
                    "-ac",
                    str(CHANNELS),
                    "-ar",
                    str(SAMPLE_RATE),
                    "-c:a",
                    "pcm_s16le",
                    "-t",
                    str(maximum + 1),
                    "-y",
                    str(temporary),
                ],
                timeout=settings.media_decode_timeout_seconds,
            )
            duration = wav_duration(temporary)
            if duration > maximum:
                raise limit_error
    except FileNotFoundError as exc:
        raise MediaError("FFmpeg and ffprobe must be installed and available on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{exc.cmd[0]} timed out while processing input media.") from exc
    except (OSError, ValueError, EOFError, wave.Error) as exc:
        raise MediaError("Could not decode the input audio.", hint=str(exc)) from exc

    return duration
