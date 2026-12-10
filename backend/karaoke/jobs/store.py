"""
karaoke/jobs/store.py
---------------------
Job directory layout and atomic state.json management.

Responsibilities (Phase 1 will fill the implementation):
  - Create and manage per-job directories under settings.jobs_dir.
  - Write state.json atomically via write-then-rename (os.replace).
  - Read state.json with locking so the API and worker agree on state.

This is a STUB in Phase 0.

DESIGN NOTE (see DECISIONS.md § Filesystem job store):
  We deliberately avoid a database in V1.  Each job is a directory named
  by its UUID.  state.json is the single source of truth.  Atomic writes
  (write to a .tmp file, then os.replace) prevent corrupt half-written JSON.

TODO(Phase 1): implement.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID


def create_job_dir(job_id: UUID) -> Path:
    """Create the directory for a new job and write an initial state.json."""
    raise NotImplementedError("TODO(Phase 1): create_job_dir")


def read_state(job_id: UUID) -> dict[str, Any]:
    """Read and return state.json for `job_id`. Raises JobNotFoundError if missing."""
    raise NotImplementedError("TODO(Phase 1): read_state")


def write_state(job_id: UUID, state: dict[str, Any]) -> None:
    """Atomically write `state` as state.json for `job_id`."""
    raise NotImplementedError("TODO(Phase 1): write_state")
