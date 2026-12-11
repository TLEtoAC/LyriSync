"""
karaoke/errors.py
-----------------
Typed pipeline errors for Karaoke Forge.

Responsibilities:
  - Define a two-tier error hierarchy: user-fixable vs internal/unexpected.
  - Carry enough structured information for the API layer (api/routes_jobs.py)
    to surface a helpful message to the UI without leaking internal stack traces.
  - Be importable anywhere without side effects (no ML imports here).

Position in flow: imported by every stage module that can raise a recoverable
error. The pipeline orchestrator (pipeline.py) catches these and writes them
to state.json so the job state reflects what went wrong and what action is needed.

SPRING ANALOGY (for the LEARN.md audience):
  `KaraokeUserError` ≈ a custom Spring ResponseStatusException with 4xx status.
  `KaraokeInternalError` ≈ a 5xx exception caught by a global @ControllerAdvice.
  `StageError` ≈ a checked exception from a specific processing @Service.

DO NOT:
  - Import heavy ML libraries here; this file must load instantly.
  - Catch-and-silently-swallow any error; always re-raise or propagate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

# ---------------------------------------------------------------------------
# Stage identifiers — mirrors the stage module names for traceability.
# ---------------------------------------------------------------------------


class Stage(str, Enum):
    """
    Identifiers for each pipeline stage.

    The string value matches the stage module filename (without .py) and the
    key used in state.json's `stages_completed` list. This makes log messages
    and state files self-documenting.
    """

    DOWNLOAD = "download"
    MEDIA = "media"
    SEPARATION = "separation"
    LYRICS = "lyrics"
    ALIGNMENT = "alignment"
    TRANSLITERATION = "transliteration"
    SUBTITLES = "subtitles"
    RENDER = "render"
    ASR_ASSIST = "asr_assist"


# ---------------------------------------------------------------------------
# Base error class
# ---------------------------------------------------------------------------


class KaraogeError(Exception):
    """
    Root base class for all Karaoke Forge errors.

    Not raised directly; use KaraokeUserError or KaraokeInternalError.
    Catching this base class will catch both kinds, which is useful in the
    pipeline orchestrator and test assertions.
    """

    def __init__(self, message: str, *, stage: Stage | None = None) -> None:
        super().__init__(message)
        self.message = message
        # The pipeline stage where the error was raised, or None if it occurred
        # outside a specific stage (e.g., during job setup).
        self.stage = stage

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dict for JSON state.json and API response bodies."""
        return {
            "error_type": type(self).__name__,
            "message": self.message,
            "stage": self.stage.value if self.stage else None,
        }


# ---------------------------------------------------------------------------
# User-fixable errors (the user can resolve without developer intervention)
# ---------------------------------------------------------------------------


class KaraokeUserError(KaraogeError):
    """
    Errors caused by bad user input that the user can fix and retry.

    The API layer should return these as 400-level HTTP responses with
    the `message` shown directly in the UI.

    Examples:
      - Upload is too large.
      - Audio file is corrupt or has no audio stream.
      - Lyrics are in the wrong script for the chosen language.
      - Lyric word count wildly mismatches audio duration.
    """

    def __init__(
        self,
        message: str,
        *,
        stage: Stage | None = None,
        hint: str = "",
    ) -> None:
        super().__init__(message, stage=stage)
        # Optional extra guidance shown below the error in the UI.
        # E.g. "Make sure your lyrics are in Malayalam (ml) script, not Latin."
        self.hint = hint

    def to_dict(self) -> dict[str, Any]:
        base = super().to_dict()
        base["hint"] = self.hint
        return base


# ---------------------------------------------------------------------------
# Internal / unexpected errors (require developer attention)
# ---------------------------------------------------------------------------


class KaraokeInternalError(KaraogeError):
    """
    Errors from unexpected conditions (bugs, model failures, OS errors).

    The API layer should return these as 500-level HTTP responses.
    The message shown to the user should NOT include raw exception details;
    those go into the server log only.

    Examples:
      - FFmpeg subprocess returned a non-zero exit code with unintelligible stderr.
      - Demucs returned stems of unequal length.
      - Atomic state.json write failed (disk full, permission error).
    """


# ---------------------------------------------------------------------------
# Stage-specific error subclasses
# These make `except MediaError` more specific than `except KaraokeUserError`,
# which simplifies stage-specific error handling in tests.
# ---------------------------------------------------------------------------


class MediaError(KaraokeUserError):
    """Raised by stages/media.py for invalid or unsupported input files."""

    def __init__(self, message: str, *, hint: str = "") -> None:
        super().__init__(message, stage=Stage.MEDIA, hint=hint)


class SeparationError(KaraokeInternalError):
    """Raised by stages/separation.py when vocal separation fails unexpectedly."""

    def __init__(self, message: str) -> None:
        super().__init__(message, stage=Stage.SEPARATION)


class LyricsError(KaraokeUserError):
    """Raised by stages/lyrics.py for lyrics that cannot be parsed or validated."""

    def __init__(self, message: str, *, hint: str = "") -> None:
        super().__init__(message, stage=Stage.LYRICS, hint=hint)


class AlignmentError(KaraokeInternalError):
    """Raised by stages/alignment.py when the aligner returns an unexpected result."""

    def __init__(self, message: str) -> None:
        super().__init__(message, stage=Stage.ALIGNMENT)


class TransliterationError(KaraokeInternalError):
    """Raised by stages/transliteration.py for unexpected romanization failures."""

    def __init__(self, message: str) -> None:
        super().__init__(message, stage=Stage.TRANSLITERATION)


class SubtitleError(KaraokeInternalError):
    """Raised by stages/subtitles.py for ASS generation failures."""

    def __init__(self, message: str) -> None:
        super().__init__(message, stage=Stage.SUBTITLES)


class RenderError(KaraokeInternalError):
    """Raised by stages/render.py when FFmpeg returns a non-zero exit code."""

    def __init__(self, message: str) -> None:
        super().__init__(message, stage=Stage.RENDER)


# ---------------------------------------------------------------------------
# Job-level errors (not tied to a single stage)
# ---------------------------------------------------------------------------


class JobNotFoundError(KaraokeUserError):
    """Raised when a job ID does not correspond to any known job directory."""

    def __init__(self, job_id: str) -> None:
        super().__init__(f"Job '{job_id}' not found.")
        self.job_id = job_id


class JobCancelledError(KaraogeError):
    """
    Raised inside a worker when a cancellation signal is detected.

    Not an error from the user's perspective; the job state is set to
    'cancelled' rather than 'failed' when this is caught by pipeline.py.
    """

    def __init__(self) -> None:
        super().__init__("Job was cancelled by the user.")


# ---------------------------------------------------------------------------
# Configuration / startup errors
# ---------------------------------------------------------------------------


@dataclass
class FontCheckError(KaraokeInternalError):
    """
    Raised during startup self-check when the configured font is missing.

    This is a startup error (not a per-job error) so it must surface
    immediately and loudly, not be caught and swallowed.

    Fields:
      font_name: the font requested in config.py
      fonts_dir: the directory that was searched
    """

    font_name: str = field(default="")
    fonts_dir: str = field(default="")

    def __init__(self, font_name: str, fonts_dir: str) -> None:
        super().__init__(
            f"Font '{font_name}' not found in '{fonts_dir}'. "
            "Add the font file to that directory and restart. "
            "See docker/fonts/README for bundling instructions."
        )
        self.font_name = font_name
        self.fonts_dir = fonts_dir


class ModelDownloadError(KaraokeInternalError):
    """
    Raised by models_registry.py when a required model cannot be downloaded.

    Includes instructions so the user knows what to fix.
    """

    def __init__(self, model_name: str, reason: str) -> None:
        super().__init__(
            f"Could not download model '{model_name}': {reason}. "
            "Check your network connection and see DOCUMENTATION.md § First Run."
        )
        self.model_name = model_name
