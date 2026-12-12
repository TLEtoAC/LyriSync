"""Run a karaoke job and resume from verified, content-addressed artifacts."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from filelock import FileLock, Timeout
from pydantic import TypeAdapter

from karaoke.config import Settings, get_settings
from karaoke.domain.types import AlignedLine, JobStatus, Language, LyricLine, RomanizedLine
from karaoke.errors import (
    JobCancelledError,
    KaraogeError,
    KaraokeInternalError,
    KaraokeUserError,
    Stage,
)
from karaoke.jobs.store import atomic_output, control_lock, write_json
from karaoke.models_registry import DEMUCS_CHECKPOINTS, MMS_REVISION, WHISPER_REVISION
from karaoke.stages.alignment import align_lyrics
from karaoke.stages.asr_assist import transcribe_vocals
from karaoke.stages.lyrics import load_lyrics
from karaoke.stages.media import extract_audio, validate_media, wav_duration
from karaoke.stages.render import check_render_environment, render_video
from karaoke.stages.separation import separate_audio
from karaoke.stages.subtitles import write_subtitles
from karaoke.stages.transliteration import WordKey, apply_timing_edits, romanize_lines
from karaoke.stages.youtube import download_youtube, youtube_url

OUTPUT_FILENAME = "song_karaoke.mp4"
logger = logging.getLogger(__name__)

_LYRICS = TypeAdapter(list[LyricLine])
_ALIGNMENT = TypeAdapter(list[AlignedLine])
_ROMANIZATION = TypeAdapter(list[RomanizedLine])
_STAGE_COUNT = 7


class _NeedsReview(Exception):
    pass


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _signature(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def publish_job_result(source: Path, output: Path, *, overwrite: bool) -> None:
    if source.resolve() == output.resolve():
        return
    with atomic_output(output, overwrite=overwrite) as temporary:
        shutil.copyfile(source, temporary)


class _JobRun:
    def __init__(self, folder: Path, progress_callback: Callable[[str, float], None] | None):
        self.stage_count = _STAGE_COUNT
        self.folder = folder
        self.progress_callback = progress_callback
        self.state_path = folder / "state.json"
        self.state: dict[str, Any] = {}
        if self.state_path.exists():
            existing = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict):
                self.state = existing
        self.completed: list[str] = []
        self.checkpoints = cast(dict[str, dict[str, Any]], self.state.get("checkpoints", {}))
        self.state.update(
            job_id=folder.name,
            status=JobStatus.RUNNING.value,
            error=None,
            progress=0.0,
            stage=None,
            stages_completed=self.completed,
            checkpoints=self.checkpoints,
        )

    def save(self) -> None:
        self.state["updated_at"] = _utc_now()
        write_json(self.state_path, self.state)

    def check_cancel(self) -> None:
        if (self.folder / ".cancel").exists():
            raise JobCancelledError()

    def stage(
        self, stage: Stage, inputs: object, files: list[Path], action: Callable[[], object]
    ) -> str:
        self.check_cancel()
        self.state["stage"] = stage.value
        self.save()
        if self.progress_callback is not None:
            self.progress_callback(stage.value, len(self.completed) / self.stage_count)

        expected = _signature([1, stage.value, inputs])
        checkpoint = self.checkpoints.get(stage.value, {})
        if checkpoint.get("inputs") == expected and all(path.is_file() for path in files):
            present = {path.name: _digest(path) for path in files}
        else:
            present = {}

        if not present or checkpoint.get("artifacts") != present:
            self.checkpoints.pop(stage.value, None)
            self.save()
            action()
            self.check_cancel()
            present = {path.name: _digest(path) for path in files}
            self.checkpoints[stage.value] = {"inputs": expected, "artifacts": present}

        self.completed.append(stage.value)
        self.state["progress"] = len(self.completed) / self.stage_count
        self.save()
        return _signature([expected, present])


def run_pipeline(
    job_dir: Path,
    audio_path: Path,
    lyrics_path: Path,
    language: Language,
    *,
    progress_callback: Callable[[str, float], None] | None = None,
    settings: Settings | None = None,
    guide_vocal: float | None = None,
    overrides: Mapping[WordKey, str] | None = None,
    timing_overrides: Mapping[WordKey, tuple[float, float]] | None = None,
    source_url: str | None = None,
    auto_lyrics: bool = False,
    lyrics_approved: bool = False,
) -> Path:
    """Run the same seven stages for a local CLI job or queued worker."""
    settings = settings or get_settings()
    guide = settings.guide_vocal_volume if guide_vocal is None else guide_vocal
    if not 0 <= guide <= 1:
        raise KaraokeUserError("Guide vocal volume must be between 0 and 1.")
    job_dir = job_dir.resolve()
    job_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    try:
        with FileLock(str(job_dir / ".run.lock"), timeout=0):
            run = _JobRun(job_dir, progress_callback)
            run.stage_count += int(bool(source_url)) + int(auto_lyrics)
            run.state.update(
                language=language.value, fake_mode=settings.fast_fake_mode, auto_lyrics=auto_lyrics
            )
            try:
                if source_url:
                    canonical = youtube_url(source_url)
                    run.stage(
                        Stage.DOWNLOAD,
                        [
                            canonical,
                            settings.max_audio_duration_seconds,
                            settings.max_upload_size_mb,
                        ],
                        [audio_path],
                        lambda: download_youtube(
                            canonical, audio_path, settings, cancel_check=run.check_cancel
                        ),
                    )
                result = _run_stages(
                    run,
                    audio_path,
                    lyrics_path,
                    language,
                    settings,
                    guide,
                    overrides or {},
                    timing_overrides or {},
                    auto_lyrics,
                    lyrics_approved,
                )
                with control_lock(job_dir):
                    run.check_cancel()
                    run.state.update(status=JobStatus.DONE.value, stage=None, output=result.name)
                    run.save()
                if progress_callback is not None:
                    progress_callback("done", 1)
                return result
            except _NeedsReview:
                with control_lock(job_dir):
                    run.state.update(
                        status=JobStatus.CANCELLED.value
                        if (job_dir / ".cancel").exists()
                        else JobStatus.REVIEW.value,
                        stage="review",
                    )
                    run.save()
                return job_dir / "draft.txt"
            except (JobCancelledError, KeyboardInterrupt) as exc:
                run.state.update(status=JobStatus.CANCELLED.value)
                run.save()
                raise JobCancelledError() from exc
            except Exception as exc:
                if isinstance(exc, KaraogeError):
                    error = exc
                else:
                    logger.exception("Karaoke job failed in %s", run.state.get("stage"))
                    error = KaraokeInternalError("Could not complete the karaoke job.")
                run.state.update(status=JobStatus.FAILED.value, error=error.to_dict())
                run.save()
                if error is exc:
                    raise
                raise error from exc
    except Timeout as exc:
        raise KaraokeUserError("This job is already running.") from exc


def _run_stages(
    run: _JobRun,
    audio: Path,
    lyrics: Path,
    language: Language,
    settings: Settings,
    guide: float,
    overrides: Mapping[WordKey, str],
    timing_overrides: Mapping[WordKey, tuple[float, float]],
    auto_lyrics: bool = False,
    lyrics_approved: bool = False,
) -> Path:
    run.check_cancel()
    folder = run.folder
    lyrics_json = folder / "lyrics.json"
    audio_wav = folder / "audio.wav"
    vocals = folder / "vocals.wav"
    instrumental = folder / "instrumental.wav"
    alignment_json = folder / "alignment.json"
    romanization_json = folder / "romanization.json"
    subtitles = folder / "karaoke.ass"
    result = folder / OUTPUT_FILENAME

    source = validate_media(audio, settings)
    fonts = check_render_environment(settings)

    def read_lyrics() -> str:
        parsed = load_lyrics(lyrics, language)
        return run.stage(
            Stage.LYRICS,
            [language.value, _LYRICS.dump_python(parsed)],
            [lyrics_json],
            lambda: write_json(lyrics_json, _LYRICS.dump_python(parsed)),
        )

    lyrics_id = read_lyrics() if not auto_lyrics else ""
    media_id = run.stage(
        Stage.MEDIA,
        [_digest(source), settings.max_audio_duration_seconds],
        [audio_wav],
        lambda: extract_audio(source, audio_wav, settings, cancel_check=run.check_cancel),
    )
    duration = wav_duration(audio_wav)
    run.state["duration_seconds"] = duration
    separation_id = run.stage(
        Stage.SEPARATION,
        [
            media_id,
            settings.separator_model,
            DEMUCS_CHECKPOINTS.get(settings.separator_model),
            settings.separator_device,
            settings.cpu_duration_cap_seconds,
            settings.fast_fake_mode,
        ],
        [vocals, instrumental],
        lambda: separate_audio(audio_wav, vocals, instrumental, settings),
    )
    if auto_lyrics:
        draft_path = folder / "draft.txt"

        def write_draft() -> None:
            draft = transcribe_vocals(vocals, language, settings, cancel_check=run.check_cancel)
            with atomic_output(draft_path) as temporary:
                temporary.write_text(draft, encoding="utf-8")

        run.stage(
            Stage.ASR_ASSIST,
            [separation_id, language.value, WHISPER_REVISION],
            [draft_path],
            write_draft,
        )
        if not lyrics_approved:
            raise _NeedsReview()
        lyrics_id = read_lyrics()
    parsed = load_lyrics(lyrics, language)
    alignment_id = run.stage(
        Stage.ALIGNMENT,
        [
            separation_id,
            lyrics_id,
            MMS_REVISION,
            settings.aligner_device,
            settings.aligner_low_score_threshold,
            settings.aligner_max_gap_seconds,
            settings.fast_fake_mode,
        ],
        [alignment_json],
        lambda: write_json(
            alignment_json, _ALIGNMENT.dump_python(align_lyrics(vocals, parsed, language, settings))
        ),
    )

    def write_romanization() -> None:
        lines = romanize_lines(
            _ALIGNMENT.validate_json(alignment_json.read_bytes()), language, overrides
        )
        edited = apply_timing_edits(lines, timing_overrides, duration)
        write_json(romanization_json, _ROMANIZATION.dump_python(edited))

    romanization_id = run.stage(
        Stage.TRANSLITERATION,
        [
            alignment_id,
            sorted((line, word, text) for (line, word), text in overrides.items()),
            sorted((line, word, timing) for (line, word), timing in timing_overrides.items()),
        ],
        [romanization_json],
        write_romanization,
    )
    subtitle_id = run.stage(
        Stage.SUBTITLES,
        [
            romanization_id,
            settings.output_video_resolution,
            settings.karaoke_font_name,
            settings.karaoke_sung_colour,
            settings.karaoke_unsung_colour,
            settings.karaoke_outline_colour,
            settings.karaoke_lead_in_seconds,
            settings.karaoke_tail_seconds,
        ],
        [subtitles],
        lambda: write_subtitles(
            subtitles,
            _ROMANIZATION.validate_json(romanization_json.read_bytes()),
            duration,
            settings,
        ),
    )
    run.stage(
        Stage.RENDER,
        [
            subtitle_id,
            separation_id,
            guide,
            settings.output_video_codec,
            settings.output_audio_codec,
            settings.output_pixel_format,
            [_digest(font) for font in fonts],
        ],
        [result],
        lambda: render_video(
            subtitles,
            instrumental,
            vocals,
            result,
            guide,
            settings,
            fonts,
            cancel_check=run.check_cancel,
        ),
    )
    return result
