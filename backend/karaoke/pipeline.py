"""
karaoke/pipeline.py
-------------------
Pipeline orchestrator for Karaoke Forge.

Responsibilities (Phase 7 will fill the full implementation):
  - Execute all pipeline stages in order.
  - Resume from the last completed stage (idempotent stages).
  - Emit progress callbacks consumed by the RQ worker and SSE endpoint.
  - Catch KaraogeError subclasses and write them to state.json.

This is a STUB in Phase 0.  Signatures are final.

TODO(Phase 7): implement full pipeline orchestration.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from karaoke.domain.types import Language


def run_pipeline(
    job_dir: Path,
    audio_path: Path,
    lyrics_path: Path,
    language: Language,
    *,
    progress_callback: Callable[[str, float], None] | None = None,
) -> Path:
    """
    Run the full pipeline for one job and return the path to the output MP4.

    Args:
        job_dir:           Directory for this job's intermediate files and state.
        audio_path:        Path to the uploaded audio/video file.
        lyrics_path:       Path to the lyrics text file (original script).
        language:          Language of the lyrics.
        progress_callback: Optional function(stage_name, fraction_complete).

    Returns:
        Path to the final rendered MP4 file.

    TODO(Phase 7): implement.
    """
    raise NotImplementedError("TODO(Phase 7): run_pipeline")
