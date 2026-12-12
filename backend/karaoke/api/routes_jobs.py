"""Upload, monitor, cancel, edit, and download a queued karaoke job."""

from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from filelock import FileLock, Timeout
from pydantic import TypeAdapter
from redis.exceptions import RedisError

from karaoke.api.schemas import (
    ApproveDraft,
    DraftLyrics,
    EditLyricsRequest,
    JobLyrics,
    JobRequest,
    JobState,
    WordEdit,
)
from karaoke.config import get_settings
from karaoke.domain.types import AlignedLine, JobStatus, Language
from karaoke.errors import LyricsError
from karaoke.jobs.queue import enqueue_job
from karaoke.jobs.store import (
    atomic_output,
    control_lock,
    create_job_dir,
    job_path,
    read_state,
    write_json,
    write_state,
)
from karaoke.pipeline import OUTPUT_FILENAME
from karaoke.stages.lyrics import parse_lyrics
from karaoke.stages.transliteration import apply_timing_edits, romanize_lines
from karaoke.stages.youtube import youtube_url

router = APIRouter(prefix="/jobs", tags=["jobs"])
_TERMINAL = {JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED}
_ALIGNMENT = TypeAdapter(list[AlignedLine])


def _queue(job_id: UUID, state: dict[str, Any]) -> None:
    dispatch_id = uuid4().hex
    state.update(
        status=JobStatus.PENDING.value, dispatch_id=dispatch_id, progress=0, stage=None, error=None
    )
    state["stages_completed"] = []
    write_state(job_id, state)
    try:
        enqueue_job(job_id, dispatch_id)
    except RedisError as exc:
        raise HTTPException(
            503, "The job queue is unavailable. Try again after Redis is running."
        ) from exc


@router.post("", status_code=202)
def submit(
    lang: Annotated[Language, Form()],
    audio: Annotated[UploadFile | None, File()] = None,
    lyrics: Annotated[str, Form()] = "",
    source_url: Annotated[str | None, Form(max_length=2048)] = None,
    auto_lyrics: Annotated[bool, Form()] = False,
    guide_vocal: Annotated[float | None, Form(ge=0, le=1, allow_inf_nan=False)] = None,
) -> JobState:
    settings = get_settings()
    if bool(audio) == bool(source_url):
        raise HTTPException(422, "Choose one source: upload a file or paste a YouTube link.")
    if source_url:
        source_url = youtube_url(source_url)
    if not auto_lyrics:
        parse_lyrics(lyrics, lang)
    limit = settings.max_upload_size_mb * 1024 * 1024
    if audio and audio.size is not None and audio.size > limit:
        raise HTTPException(
            413, f"Audio exceeds the {settings.max_upload_size_mb} MiB upload limit."
        )
    job_id = uuid4()
    folder = create_job_dir(job_id)
    filename = (
        Path((audio.filename or "track").replace("\\", "/")).name[:240]
        if audio
        else f"youtube_{(source_url or '').rsplit('=', 1)[-1]}"
    )
    request = JobRequest(
        language=lang,
        filename=filename,
        source_url=source_url,
        auto_lyrics=auto_lyrics,
        guide_vocal=settings.guide_vocal_volume if guide_vocal is None else guide_vocal,
    )
    try:
        if audio:
            with atomic_output(folder / "input.media") as temporary, temporary.open("wb") as output:
                total = 0
                while chunk := audio.file.read(1024 * 1024):
                    total += len(chunk)
                    if total > limit:
                        raise HTTPException(413, "Audio exceeds the upload limit.")
                    output.write(chunk)
                if not total:
                    raise HTTPException(422, "The audio upload is empty.")
        if not auto_lyrics:
            with atomic_output(folder / "lyrics.txt") as temporary:
                temporary.write_text(lyrics, encoding="utf-8")
        write_json(folder / "request.json", request.model_dump(mode="json"))
    except BaseException:
        shutil.rmtree(folder)
        raise

    with control_lock(folder):
        state = read_state(job_id)
        state.update(
            filename=filename,
            language=lang.value,
            fake_mode=settings.fast_fake_mode,
            auto_lyrics=auto_lyrics,
        )
        try:
            _queue(job_id, state)
        except HTTPException as exc:
            state.update(status=JobStatus.FAILED.value, error={"message": str(exc.detail)})
            write_state(job_id, state)
            raise
    return JobState.model_validate(state)


@router.get("/{job_id}")
def status(job_id: UUID) -> JobState:
    return JobState.model_validate(read_state(job_id))


@router.get("/{job_id}/events")
async def events(job_id: UUID, request: Request) -> StreamingResponse:
    initial = status(job_id)

    async def stream() -> AsyncIterator[str]:
        current = initial
        prior = ""
        while True:
            payload = current.model_dump_json()
            if payload != prior:
                yield f"data: {payload}\n\n"
                prior = payload
            if current.status in _TERMINAL | {JobStatus.REVIEW} or await request.is_disconnected():
                return
            await asyncio.sleep(0.5)
            current = status(job_id)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{job_id}/cancel", status_code=202)
def cancel(job_id: UUID) -> JobState:
    folder = job_path(job_id)
    status(job_id)
    with control_lock(folder):
        state = read_state(job_id)
        if JobStatus(state["status"]) not in _TERMINAL:
            with atomic_output(folder / ".cancel"):
                pass
            try:
                with FileLock(str(folder / ".run.lock"), timeout=0):
                    state.update(status=JobStatus.CANCELLED.value)
                    write_state(job_id, state)
            except Timeout:
                pass
    return JobState.model_validate(state)


@router.get("/{job_id}/lyrics")
def lyrics_for_job(job_id: UUID) -> JobLyrics:
    state = status(job_id)
    if state.status is not JobStatus.DONE:
        raise HTTPException(409, "Lyrics are available when the karaoke job finishes.")
    lines = json.loads((job_path(job_id) / "romanization.json").read_text(encoding="utf-8"))
    return JobLyrics(lines=lines)


@router.patch("/{job_id}/lyrics", status_code=202)
def update_lyrics(job_id: UUID, edit: EditLyricsRequest) -> JobState:
    folder = job_path(job_id)
    status(job_id)
    with control_lock(folder):
        try:
            with FileLock(str(folder / ".run.lock"), timeout=0):
                state = read_state(job_id)
                if state["status"] != JobStatus.DONE.value:
                    raise HTTPException(409, "Wait for the current job to finish before editing.")
                request_path = folder / "request.json"
                request = JobRequest.model_validate_json(request_path.read_bytes())
                aligned = _ALIGNMENT.validate_json((folder / "alignment.json").read_bytes())
                keys = {
                    (word.line_index, word.word_index) for line in aligned for word in line.words
                }
                if any((word.line_index, word.word_index) not in keys for word in edit.words):
                    raise HTTPException(422, "An edit refers to a word outside the current lyrics.")
                merged = {(w.line_index, w.word_index): w for w in request.edits}
                for word in edit.words:
                    key = word.line_index, word.word_index
                    previous = merged.get(key)
                    previous_fields = previous.model_dump() if previous else {}
                    merged[key] = WordEdit.model_validate(
                        previous_fields | word.model_dump(exclude_unset=True)
                    )
                edits = list(merged.values())
                text_edits = {
                    (w.line_index, w.word_index): w.text for w in edits if w.text is not None
                }
                timing_edits = {
                    (w.line_index, w.word_index): (w.start, w.end)
                    for w in edits
                    if w.start is not None and w.end is not None
                }
                lines = romanize_lines(aligned, request.language, text_edits)
                apply_timing_edits(lines, timing_edits, state["duration_seconds"])

                before = dict(state)
                write_json(
                    request_path,
                    request.model_copy(update={"edits": edits}).model_dump(mode="json"),
                )
                try:
                    _queue(job_id, state)
                except HTTPException:
                    write_json(request_path, request.model_dump(mode="json"))
                    write_state(job_id, before)
                    raise
        except Timeout as exc:
            raise HTTPException(409, "This job is already running.") from exc
    return JobState.model_validate(state)


@router.get("/{job_id}/download")
def download(job_id: UUID, inline: bool = False) -> FileResponse:
    state = status(job_id)
    path = job_path(job_id) / OUTPUT_FILENAME
    if state.status is not JobStatus.DONE or not path.is_file():
        raise HTTPException(409, "The karaoke video is not ready.")
    name = Path(state.filename or "song").stem or "song"
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"{name}_karaoke.mp4",
        content_disposition_type="inline" if inline else "attachment",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/{job_id}/files/{artifact}")
def download_artifact(
    job_id: UUID,
    artifact: Literal["vocals", "instrumental", "lyrics", "subtitles"],
    inline: bool = False,
) -> FileResponse:
    """Serve only named, completed job artifacts; support audio byte-range previews."""
    state = status(job_id)
    artifacts = {
        "vocals": ("vocals.wav", "audio/wav"),
        "instrumental": ("instrumental.wav", "audio/wav"),
        "lyrics": ("lyrics.txt", "text/plain; charset=utf-8"),
        "subtitles": ("karaoke.ass", "text/plain; charset=utf-8"),
    }
    filename, media_type = artifacts[artifact]
    path = job_path(job_id) / filename
    if state.status is not JobStatus.DONE or not path.is_file():
        raise HTTPException(409, "This file is available when processing finishes.")
    name = Path(state.filename or "song").stem or "song"
    return FileResponse(
        path,
        media_type=media_type,
        filename=f"{name}_{artifact}{path.suffix}",
        content_disposition_type="inline" if inline else "attachment",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/{job_id}/draft")
def get_draft(job_id: UUID) -> DraftLyrics:
    state = status(job_id)
    if state.status is not JobStatus.REVIEW:
        raise HTTPException(409, "This job is not awaiting lyric review.")
    folder = job_path(job_id)
    request = JobRequest.model_validate_json((folder / "request.json").read_bytes())
    draft = (folder / "draft.txt").read_text(encoding="utf-8")
    warning = None
    try:
        parse_lyrics(draft, request.language)
    except LyricsError as exc:
        warning = str(exc)
    return DraftLyrics(lyrics=draft, language=request.language, warning=warning)


@router.post("/{job_id}/draft/approve", status_code=202)
def approve_draft(job_id: UUID, edit: ApproveDraft) -> JobState:
    folder = job_path(job_id)
    status(job_id)
    with control_lock(folder):
        try:
            with FileLock(str(folder / ".run.lock"), timeout=0):
                state = read_state(job_id)
                if state["status"] != JobStatus.REVIEW.value:
                    raise HTTPException(409, "This job is not awaiting lyric review.")
                request_path = folder / "request.json"
                request = JobRequest.model_validate_json(request_path.read_bytes())
                parse_lyrics(edit.lyrics, request.language)
                before = dict(state)
                with atomic_output(folder / "lyrics.txt") as temporary:
                    temporary.write_text(edit.lyrics, encoding="utf-8")
                write_json(
                    request_path,
                    request.model_copy(update={"lyrics_approved": True}).model_dump(mode="json"),
                )
                try:
                    _queue(job_id, state)
                except HTTPException:
                    write_json(request_path, request.model_dump(mode="json"))
                    write_state(job_id, before)
                    raise
        except Timeout as exc:
            raise HTTPException(
                409, "The worker is finishing the draft. Try again shortly."
            ) from exc
    return JobState.model_validate(state)
