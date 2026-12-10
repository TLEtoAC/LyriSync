"""Filesystem-backed job state and atomic artifact publication."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from filelock import FileLock

from karaoke.config import get_settings
from karaoke.domain.types import JobStatus
from karaoke.errors import JobNotFoundError


@contextmanager
def atomic_output(destination: Path, *, overwrite: bool = True) -> Iterator[Path]:
    """Publish the completed file on the same filesystem in a single rename."""
    fd, name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.stem}-", suffix=destination.suffix
    )
    os.close(fd)
    temporary = Path(name)
    try:
        yield temporary
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        if overwrite:
            temporary.replace(destination)
        else:
            os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path: Path, data: Any) -> None:
    with atomic_output(path) as temporary:
        temporary.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )


def control_lock(folder: Path) -> FileLock:
    """Serialize job dispatch and cancellation without holding the execution lock."""
    return FileLock(str(folder / ".control.lock"), timeout=10)


def job_path(job_id: UUID) -> Path:
    return get_settings().jobs_dir.resolve() / str(job_id)


def create_job_dir(job_id: UUID) -> Path:
    """Create an isolated workspace and publish its initial state."""
    folder = job_path(job_id)
    folder.mkdir(mode=0o700, parents=True)
    try:
        write_state(
            job_id,
            {
                "job_id": str(job_id),
                "status": JobStatus.PENDING.value,
                "stages_completed": [],
                "created_at": datetime.now(UTC).isoformat(),
            },
        )
    except BaseException:
        folder.rmdir()
        raise
    return folder


def read_state(job_id: UUID) -> dict[str, Any]:
    """Read the last complete state snapshot."""
    try:
        data = json.loads((job_path(job_id) / "state.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise JobNotFoundError(str(job_id)) from exc
    if not isinstance(data, dict):
        raise ValueError("Invalid job state: expected an object.")
    return data


def write_state(job_id: UUID, state: dict[str, Any]) -> None:
    """Replace the entire state snapshot atomically."""
    write_json(job_path(job_id) / "state.json", state)
