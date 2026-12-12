"""RQ worker entry point for API-submitted jobs."""

from __future__ import annotations

import logging
from uuid import UUID

from rq import Queue, SpawnWorker
from rq.serializers import JSONSerializer

from karaoke.api.schemas import JobRequest
from karaoke.config import get_settings
from karaoke.domain.types import JobStatus
from karaoke.errors import JobCancelledError
from karaoke.jobs.queue import redis_connection
from karaoke.jobs.store import control_lock, job_path, read_state
from karaoke.pipeline import run_pipeline


def process_job(job_id: str, dispatch_id: str) -> None:
    identifier = UUID(job_id)
    folder = job_path(identifier)
    with control_lock(folder):
        state = read_state(identifier)
        if state.get("dispatch_id") != dispatch_id or state["status"] != JobStatus.PENDING.value:
            return
        request = JobRequest.model_validate_json((folder / "request.json").read_bytes())

    text_edits = {
        (word.line_index, word.word_index): word.text
        for word in request.edits
        if word.text is not None
    }
    timing_edits = {
        (word.line_index, word.word_index): (word.start, word.end)
        for word in request.edits
        if word.start is not None and word.end is not None
    }
    try:
        run_pipeline(
            folder,
            folder / "input.media",
            folder / "lyrics.txt",
            request.language,
            guide_vocal=request.guide_vocal,
            source_url=request.source_url,
            auto_lyrics=request.auto_lyrics,
            lyrics_approved=request.lyrics_approved,
            overrides=text_edits,
            timing_overrides=timing_edits,
        )
    except JobCancelledError:
        return


def run_worker() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    with redis_connection(settings) as connection:
        queue = Queue(settings.rq_queue_name, connection=connection, serializer=JSONSerializer)
        SpawnWorker([queue], connection=connection, serializer=JSONSerializer).work()
