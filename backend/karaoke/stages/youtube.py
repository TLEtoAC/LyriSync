"""Download a single public YouTube video's audio into the job workspace."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from karaoke.config import Settings
from karaoke.errors import KaraokeUserError, Stage
from karaoke.jobs.store import atomic_output
from karaoke.stages.media import run_media_tool


def youtube_url(value: str) -> str:
    """Canonicalize known video URL forms; never send arbitrary hosts to yt-dlp."""
    try:
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme not in {"https", "http"}
            or parsed.username
            or parsed.password
            or parsed.port
        ):
            raise ValueError
        host = (parsed.hostname or "").lower()
        parts = parsed.path.strip("/").split("/")
        video_id = ""
        if host == "youtu.be" and len(parts) == 1:
            video_id = parts[0]
        elif host in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
            if parsed.path == "/watch":
                video_id = parse_qs(parsed.query).get("v", [""])[0]
            elif len(parts) == 2 and parts[0] in {"shorts", "embed", "live"}:
                video_id = parts[1]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ValueError
    except ValueError as exc:
        raise KaraokeUserError(
            "Paste a YouTube video link, such as https://youtu.be/VIDEO_ID.", stage=Stage.DOWNLOAD
        ) from exc
    return f"https://www.youtube.com/watch?v={video_id}"


def download_youtube(
    url: str,
    destination: Path,
    settings: Settings,
    *,
    cancel_check: Callable[[], None] | None = None,
) -> None:
    url = youtube_url(url)
    limit = settings.max_upload_size_mb * 1024 * 1024
    base = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--no-playlist",
        "--no-cache-dir",
        "--no-progress",
        "--socket-timeout",
        "20",
        "--retries",
        "2",
        "--fragment-retries",
        "2",
        "--js-runtimes",
        "node",
        "--format",
        "bestaudio/best",
        "--max-filesize",
        str(limit),
    ]
    try:
        info = json.loads(
            run_media_tool(
                [*base, "--dump-single-json", "--skip-download", "--", url],
                timeout=settings.media_probe_timeout_seconds,
                cancel_check=cancel_check,
            )
        )
        duration = info.get("duration")
        if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming"}:
            raise KaraokeUserError(
                "Live streams are not supported. Choose a finished video.", stage=Stage.DOWNLOAD
            )
        if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
            raise KaraokeUserError("Could not determine this video's length.", stage=Stage.DOWNLOAD)
        if duration > settings.max_audio_duration_seconds:
            raise KaraokeUserError(
                f"Video exceeds the {settings.max_audio_duration_seconds:g}-second duration limit.",
                stage=Stage.DOWNLOAD,
            )
        with TemporaryDirectory(prefix=".youtube-", dir=destination.parent) as temporary:
            work = Path(temporary)

            def check_download() -> None:
                if cancel_check:
                    cancel_check()
                if sum(path.stat().st_size for path in work.rglob("*") if path.is_file()) > limit:
                    raise KaraokeUserError(
                        "YouTube download exceeds the upload size limit.", stage=Stage.DOWNLOAD
                    )

            run_media_tool(
                [*base, "--output", str(work / "source.%(ext)s"), "--", url],
                timeout=settings.youtube_download_timeout_seconds,
                cancel_check=check_download,
            )
            files = [
                p
                for p in work.glob("source.*")
                if p.is_file() and p.suffix not in {".part", ".ytdl"}
            ]
            if len(files) != 1 or files[0].stat().st_size == 0:
                raise KaraokeUserError(
                    "No audio was downloaded. The video may be unavailable or too large.",
                    stage=Stage.DOWNLOAD,
                )
            check_download()
            with atomic_output(destination) as output:
                shutil.copyfile(files[0], output)
    except subprocess.TimeoutExpired as exc:
        raise KaraokeUserError(
            "YouTube download timed out. Try again or upload the file.", stage=Stage.DOWNLOAD
        ) from exc
    except (OSError, ValueError) as exc:
        if "429" in str(exc) or "not a bot" in str(exc):
            raise KaraokeUserError(
                "YouTube blocked this download with a rate limit or sign-in check. Try again later or upload the audio/video file instead.",
                stage=Stage.DOWNLOAD,
            ) from exc
        raise KaraokeUserError(
            "Could not download this YouTube video. It may be private, restricted, or temporarily blocked. Try uploading the file instead.",
            stage=Stage.DOWNLOAD,
        ) from exc
