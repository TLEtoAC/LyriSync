"""
karaoke/jobs/queue.py
---------------------
RQ enqueue, cancel, and status helpers.

Stub — Phase 8 implementation.

TODO(Phase 8): implement enqueue_job, cancel_job, job_status.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID


def enqueue_job(job_id: UUID, **kwargs: Any) -> None:
    """Enqueue a pipeline job in the RQ queue."""
    raise NotImplementedError("TODO(Phase 8): enqueue_job")


def cancel_job(job_id: UUID) -> None:
    """Signal an in-progress or queued job to cancel."""
    raise NotImplementedError("TODO(Phase 8): cancel_job")


def job_status(job_id: UUID) -> dict[str, Any]:
    """Return the current RQ status for a job."""
    raise NotImplementedError("TODO(Phase 8): job_status")
