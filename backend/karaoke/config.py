"""
karaoke/config.py
-----------------
Centralised, typed application settings for Karaoke Forge.

Responsibilities:
  - Define every tuneable parameter (paths, timeouts, model names, feature flags).
  - Load values from environment variables with documented defaults.
  - Expose a single `get_settings()` function so the rest of the codebase never
    reads `os.environ` directly.

Position in flow: imported first by `cli.py`, `api/app.py`, and `jobs/worker.py`
before any other karaoke module.

SPRING ANALOGY (for the LEARN.md audience):
  `Settings` ≈ a Spring `@ConfigurationProperties` class + `application.yml`.
  `get_settings()` with `@lru_cache` ≈ a singleton `@Bean`.
  Environment variables ≈ Spring Profiles / externalized config.

DO NOT:
  - Hard-code any path, port, model name, or font here.
  - Add settings that belong to a specific stage inside this file; each stage
    module reads the global settings it needs.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All runtime configuration for Karaoke Forge.

    Every field can be overridden by an environment variable with the same name
    (case-insensitive) or by a `.env` file in the working directory.

    Sections:
      1. Paths & storage
      2. Media limits
      3. Vocal separation
      4. Alignment
      5. Rendering
      6. API / queue
      7. Feature flags
    """

    model_config = SettingsConfigDict(
        env_prefix="KARAOKE_",  # e.g. KARAOKE_JOBS_DIR=/tmp/karaoke-jobs
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        # Pydantic v2: ignore extra env vars so the container environment
        # does not break the app when it has unrelated variables set.
        extra="ignore",
    )

    # -------------------------------------------------------------------------
    # 1. Paths & storage
    # -------------------------------------------------------------------------

    jobs_dir: Path = Field(
        default=Path("jobs"),
        description=(
            "Root directory for per-job working directories. "
            "Each job creates a subdirectory named by its UUID. "
            "Should be on a volume with enough space for audio stems and video output."
        ),
    )

    models_dir: Path = Field(
        default=Path("models"),
        description=(
            "Directory where downloaded model weights are cached. "
            "Weights are never committed to the repo; they are downloaded at first run. "
            "See models_registry.py for the download logic."
        ),
    )

    fonts_dir: Path = Field(
        default=Path("fonts"),
        description=(
            "Directory containing fonts to pass to libass via the `fontsdir` option. "
            "Must contain at least one font file; a startup self-check in render.py "
            "will fail loudly if the directory is empty or the requested font is missing."
        ),
    )

    # -------------------------------------------------------------------------
    # 2. Media limits
    # -------------------------------------------------------------------------

    max_upload_size_mb: int = Field(
        default=500,
        gt=0,
        description="Maximum audio/video upload size in megabytes. Enforced in api/routes_jobs.py.",
    )

    max_audio_duration_seconds: int = Field(
        default=600,
        gt=0,
        description=(
            "Maximum allowed audio duration in seconds (default 10 minutes). "
            "CPU-only mode may impose a stricter limit via cpu_duration_cap_seconds."
        ),
    )

    cpu_duration_cap_seconds: int = Field(
        default=300,
        gt=0,
        description=(
            "Stricter duration cap applied when no CUDA device is detected, "
            "to avoid unreasonably long CPU-only separation runs."
        ),
    )

    media_probe_timeout_seconds: float = Field(default=30, gt=0, allow_inf_nan=False)
    media_decode_timeout_seconds: float = Field(default=180, gt=0, allow_inf_nan=False)

    # -------------------------------------------------------------------------
    # 3. Vocal separation
    # -------------------------------------------------------------------------

    separator_model: str = Field(
        default="htdemucs_ft",
        description=(
            "Demucs model name to use for vocal/instrumental separation. "
            "`htdemucs_ft` is the default fine-tuned 4-stem model. "
            "Must match a model name accepted by `demucs.api.Separator`. "
            "See DECISIONS.md § Separator choice."
        ),
    )

    separator_device: str = Field(
        default="auto",
        description=(
            "Torch device for the separator: 'cuda', 'cpu', or 'auto'. "
            "'auto' selects CUDA if available, falls back to CPU."
        ),
    )

    separator_batch_size: int = Field(
        default=1,
        description=(
            "Batch size for Demucs. Increase on high-VRAM GPUs for faster separation; "
            "reduce if you see CUDA out-of-memory errors."
        ),
    )

    # -------------------------------------------------------------------------
    # 4. Alignment
    # -------------------------------------------------------------------------

    aligner_device: str = Field(
        default="auto",
        description="Torch device for the CTC aligner: 'cuda', 'cpu', or 'auto'.",
    )

    aligner_low_score_threshold: float = Field(
        default=0.70,
        description=(
            "Alignment confidence scores below this value cause the word to be "
            "flagged in alignment.json and highlighted in the UI review screen. "
            "Range: 0.0–1.0. Lower = more permissive; higher = stricter flagging."
        ),
    )

    aligner_max_gap_seconds: float = Field(
        default=2.0,
        description=(
            "Gaps larger than this between adjacent aligned words inside the same "
            "lyric line are flagged as suspicious (possible lyrics mismatch)."
        ),
    )

    # -------------------------------------------------------------------------
    # 5. Rendering
    # -------------------------------------------------------------------------

    render_timeout_seconds: float = Field(default=900, gt=0, allow_inf_nan=False)

    output_video_codec: str = Field(
        default="libx264",
        description="FFmpeg video codec for the final output. Must produce H.264.",
    )

    output_audio_codec: str = Field(
        default="aac",
        description="FFmpeg audio codec for the final output.",
    )

    output_pixel_format: str = Field(
        default="yuv420p",
        description=(
            "FFmpeg pixel format. yuv420p ensures broad player compatibility. "
            "Do not change unless you have a specific reason."
        ),
    )

    output_video_resolution: str = Field(
        default="1920x1080",
        description="Output video resolution as WxH. E.g. '1920x1080', '1280x720'.",
    )

    karaoke_font_name: str = Field(
        default="Noto Sans",
        description=(
            "Font family name to use for the karaoke subtitle track. "
            "Must match a font present in fonts_dir. "
            "If the font is missing, the startup self-check in render.py will raise."
        ),
    )

    # Colour values are in ASS &HAABBGGRR hex format.
    karaoke_unsung_colour: str = Field(
        default="&H00FFFFFF",  # white
        description="ASS colour for not-yet-sung syllables.",
    )

    karaoke_sung_colour: str = Field(
        default="&H0000FFFF",  # yellow
        description="ASS colour for the word currently being highlighted (\\kf sweep).",
    )

    karaoke_outline_colour: str = Field(
        default="&H80000000",  # semi-transparent black
        description="ASS outline colour for readability over any background.",
    )

    karaoke_lead_in_seconds: float = Field(
        default=1.0,
        ge=0,
        allow_inf_nan=False,
        description=(
            "Seconds before the first word of a lyric line that the line appears on screen. "
            "See DECISIONS.md § ASS centisecond drift."
        ),
    )

    karaoke_tail_seconds: float = Field(
        default=0.5,
        ge=0,
        allow_inf_nan=False,
        description="Seconds the last word of a lyric line stays on screen after it ends.",
    )

    guide_vocal_volume: float = Field(
        default=0.0,
        description=(
            "Volume (0.0–1.0) for the guide vocal mixed into the output. "
            "0.0 = instrumental only. User-overridable per job."
        ),
    )

    # -------------------------------------------------------------------------
    # 6. API / queue
    # -------------------------------------------------------------------------

    api_host: str = Field(default="0.0.0.0", description="Host for uvicorn.")
    api_port: int = Field(default=8000, description="Port for uvicorn.")

    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL for RQ job queue.",
    )

    rq_queue_name: str = Field(
        default="karaoke",
        description="RQ queue name. Worker and API must use the same value.",
    )

    rq_job_timeout_seconds: int = Field(default=3600, gt=0)

    api_cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    job_ttl_seconds: int = Field(
        default=86_400,  # 24 hours
        gt=0,
        description=(
            "Seconds after completion before a job directory and its artifacts "
            "are eligible for deletion by the cleanup task."
        ),
    )

    # -------------------------------------------------------------------------
    # 7. Feature flags
    # -------------------------------------------------------------------------

    enable_asr_assist: bool = Field(
        default=False,
        description=(
            "Enable the Hindi ASR assist feature (Phase 10). "
            "When True, faster-whisper is loaded on demand. "
            "Malayalam ASR is not supported in V1."
        ),
    )

    fast_fake_mode: bool = Field(
        default=False,
        description=(
            "Replace heavy ML stages with deterministic stubs for fast CI testing. "
            "NEVER enable in production. See tests/ for stub implementations."
        ),
    )

    # -------------------------------------------------------------------------
    # Validators
    # -------------------------------------------------------------------------

    @field_validator("output_video_resolution")
    @classmethod
    def validate_resolution(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9]{1,4}x[0-9]{1,4}", value):
            raise ValueError("Use a video resolution in WxH format.")
        width, height = (int(part) for part in value.split("x"))
        if any(side < 2 or side > 7680 or side % 2 for side in (width, height)):
            raise ValueError("Video dimensions must be even and within 2–7680 pixels.")
        return f"{width}x{height}"

    @property
    def video_dimensions(self) -> tuple[int, int]:
        width, height = self.output_video_resolution.split("x")
        return int(width), int(height)

    @field_validator("karaoke_sung_colour", "karaoke_unsung_colour", "karaoke_outline_colour")
    @classmethod
    def validate_ass_colour(cls, value: str) -> str:
        if not re.fullmatch(r"&H[0-9a-fA-F]{8}", value):
            raise ValueError("Use an ASS colour in &HAABBGGRR format.")
        return value.upper()

    @field_validator("karaoke_font_name")
    @classmethod
    def validate_font_name(cls, value: str) -> str:
        if not value.strip() or any(character in value for character in ",\r\n\x00"):
            raise ValueError("Use a font family name without commas or control characters.")
        return value.strip()

    @field_validator("separator_device", "aligner_device")
    @classmethod
    def validate_device(cls, value: str) -> str:
        """Reject device strings that are not recognised to catch typos early."""
        allowed = {"auto", "cpu", "cuda"}
        if value not in allowed and not re.fullmatch(r"cuda:[0-9]+", value):
            raise ValueError(f"Device '{value}' is not valid. Use one of {allowed} or 'cuda:<n>'.")
        return value

    @field_validator("guide_vocal_volume")
    @classmethod
    def validate_volume(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("guide_vocal_volume must be between 0.0 and 1.0.")
        return value

    @field_validator("aligner_low_score_threshold")
    @classmethod
    def validate_threshold(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("aligner_low_score_threshold must be between 0.0 and 1.0.")
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the singleton Settings instance.

    Uses @lru_cache so the .env file is read exactly once per process.
    In tests, call `get_settings.cache_clear()` before patching environment
    variables to get a fresh instance.

    Safe to call from: API process, worker process, CLI process.
    """
    return Settings()


def resolve_path(relative: Path, base: Path | None = None) -> Path:
    """
    Resolve a settings path relative to `base` (default: current working directory).

    Utility used by stage modules so they never hard-code absolute paths.
    Example:
        jobs_dir = resolve_path(get_settings().jobs_dir)
    """
    if base is None:
        base = Path(os.getcwd())
    resolved = (base / relative).resolve()
    return resolved
