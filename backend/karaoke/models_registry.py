"""
karaoke/models_registry.py
--------------------------
Runtime model download, caching, and license manifest for Karaoke Forge.

Responsibilities:
  - Maintain a typed registry of every ML model used in the pipeline.
  - Download model weights at first run (never bundle them in the repo or image).
  - Print a license notice for each model the first time it is used.
  - Provide a `ensure_model(name)` function that stage modules call before
    loading; it handles caching so the download runs only once.
  - Write a machine-readable `THIRD_PARTY_LICENSES.md` stub if one does not
    exist (the full text is maintained manually per DECISIONS.md).

Position in flow: called by stages/separation.py and stages/alignment.py
before loading model weights.  Also called at startup by the CLI's `--check`
flag and by the Docker HEALTHCHECK.

SPRING ANALOGY (for the LEARN.md audience):
  `ModelRegistry` ≈ a Spring @Component that lazy-initialises heavyweight
  resources on first use, backed by a local cache directory.

License notes (see THIRD_PARTY_LICENSES.md for full text):
  - Demucs model weights:  various; htdemucs_ft is MIT for the code,
    but model weights are released under a separate licence.
    See https://github.com/facebookresearch/demucs#license
  - MMS aligner weights:   CC-BY-NC-4.0 (non-commercial use only).
    See https://github.com/facebookresearch/fairseq/tree/main/examples/mms
  - faster-whisper weights: MIT (OpenAI Whisper) + CTranslate2 (MIT).

DO NOT:
  - Download weights inside a request handler; call ensure_model() from the
    worker process only (stage modules enforce this).
  - Hard-code download URLs; use the library's own download API where possible.
  - Silently swallow download errors; raise ModelDownloadError with instructions.

TODO(Phase 2): implement actual download logic for Demucs weights.
TODO(Phase 4): implement actual download logic for MMS aligner weights.
TODO(Phase 10): implement actual download logic for faster-whisper weights.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from karaoke.config import get_settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Model descriptor dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ModelInfo:
    """
    Static descriptor for one ML model used in the pipeline.

    Fields:
      name:         Short identifier used as the cache directory name.
      display_name: Human-readable name for log messages and license notice.
      stage:        Which pipeline stage uses this model.
      license_spdx: SPDX identifier (or "LicenseRef-<custom>" for non-SPDX).
      license_url:  Canonical URL for the full licence text.
      is_commercial_ok: False if the licence restricts commercial use
                        (e.g., CC-BY-NC-4.0).
      download_note: What to tell the user if the download fails.
    """

    name: str
    display_name: str
    stage: str
    license_spdx: str
    license_url: str
    is_commercial_ok: bool
    download_note: str = ""


# ---------------------------------------------------------------------------
# Registry — single source of truth for all models
# ---------------------------------------------------------------------------

# NOTE: When adding a new model, also update THIRD_PARTY_LICENSES.md.
_REGISTRY: dict[str, ModelInfo] = {
    "htdemucs_ft": ModelInfo(
        name="htdemucs_ft",
        display_name="Demucs htdemucs_ft (vocal/instrumental separation)",
        stage="separation",
        license_spdx="MIT",
        license_url="https://github.com/facebookresearch/demucs/blob/main/LICENSE",
        is_commercial_ok=True,
        download_note=(
            "Demucs downloads its weights automatically on first run via torch.hub. "
            "Ensure you have an internet connection the first time the separation "
            "stage runs. Weights are cached in the models_dir configured in config.py."
        ),
    ),
    "mms-aligner": ModelInfo(
        name="mms-aligner",
        display_name="MMS Forced Aligner (ctc-forced-aligner, Wav2Vec2)",
        stage="alignment",
        # CC-BY-NC-4.0 is not an SPDX identifier; use the LicenseRef convention.
        license_spdx="LicenseRef-CC-BY-NC-4.0",
        license_url="https://creativecommons.org/licenses/by-nc/4.0/",
        is_commercial_ok=False,
        download_note=(
            "The MMS aligner weights are licensed CC-BY-NC-4.0 (non-commercial only). "
            "They are downloaded automatically by ctc-forced-aligner on first use. "
            "By using this model you agree to the CC-BY-NC-4.0 terms. "
            "See THIRD_PARTY_LICENSES.md for the full text."
        ),
    ),
    "faster-whisper-medium": ModelInfo(
        name="faster-whisper-medium",
        display_name="faster-whisper medium (Hindi draft transcription, Phase 10)",
        stage="asr_assist",
        license_spdx="MIT",
        license_url="https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE",
        is_commercial_ok=True,
        download_note=(
            "faster-whisper downloads model weights from Hugging Face on first use. "
            "Weights are cached in the HuggingFace cache directory. "
            "Ensure KARAOKE_ENABLE_ASR_ASSIST=true before this stage runs."
        ),
    ),
}


def list_models() -> list[ModelInfo]:
    """Return all registered models. Used by the license manifest writer."""
    return list(_REGISTRY.values())


def get_model_info(name: str) -> ModelInfo:
    """
    Retrieve the ModelInfo for `name`.

    Raises:
        KeyError: if `name` is not in the registry (programmer error).
    """
    if name not in _REGISTRY:
        raise KeyError(
            f"Model '{name}' is not in the registry. "
            "Add it to _REGISTRY in models_registry.py before using it."
        )
    return _REGISTRY[name]


# ---------------------------------------------------------------------------
# Ensure-model: download gate called by stage modules
# ---------------------------------------------------------------------------


def ensure_model(name: str) -> Path:
    """
    Ensure a model's weights are available locally, downloading if necessary.

    Returns the local directory where the model is cached (or where the
    stage module should tell the library to look).

    Called from: worker process only, inside a stage module, never from a
    request handler.

    Side effects:
      - Prints a one-time license notice for non-commercial models.
      - Writes a `.downloaded` sentinel file inside the cache directory
        so subsequent calls skip the network check.

    TODO(Phase 2): fill in real download logic for Demucs.
    TODO(Phase 4): fill in real download logic for MMS aligner.
    TODO(Phase 10): fill in real download logic for faster-whisper.
    """
    info = get_model_info(name)  # raises KeyError on unknown name
    settings = get_settings()
    cache_dir = (settings.models_dir / name).resolve()
    sentinel = cache_dir / ".downloaded"

    if sentinel.exists():
        logger.debug("Model '%s' already cached at %s", name, cache_dir)
        return cache_dir

    # First use: print licence notice.
    _print_license_notice(info)

    # TODO(Phase 2/4/10): actual download; for now just create the directory
    # so the sentinel write below doesn't fail.  Real stage modules will
    # trigger library-managed downloads (torch.hub, huggingface_hub, etc.)
    # and call mark_model_downloaded() when done.
    cache_dir.mkdir(parents=True, exist_ok=True)
    logger.info(
        "Model '%s' not yet cached. It will be downloaded by the library on first use.",
        name,
    )
    return cache_dir


def mark_model_downloaded(name: str) -> None:
    """
    Write the `.downloaded` sentinel after a successful library-managed download.

    Stage modules call this after the library has finished fetching weights,
    so subsequent `ensure_model` calls skip the licence notice and log message.
    """
    settings = get_settings()
    cache_dir = (settings.models_dir / name).resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / ".downloaded").touch()
    logger.info("Model '%s' marked as downloaded at %s.", name, cache_dir)


def _print_license_notice(info: ModelInfo) -> None:
    """
    Print a one-time, human-readable licence notice to stdout.

    For non-commercial models this is a prominent warning; for permissive
    models it is an informational log line.
    """
    if not info.is_commercial_ok:
        # Use print() (not logger) so it appears even when log level is WARNING.
        print(
            "\n"
            "┌─────────────────────────────────────────────────────────┐\n"
            "│  LICENCE NOTICE                                         │\n"
            f"│  Model: {info.display_name:<49}│\n"
            f"│  Licence: {info.license_spdx:<47}│\n"
            "│  NON-COMMERCIAL USE ONLY.                               │\n"
            f"│  Full text: {info.license_url:<45}│\n"
            "│  By continuing you agree to the terms above.            │\n"
            "└─────────────────────────────────────────────────────────┘\n"
        )
    else:
        logger.info(
            "Using model '%s' (licence: %s — %s).",
            info.display_name,
            info.license_spdx,
            info.license_url,
        )


# ---------------------------------------------------------------------------
# License manifest writer
# ---------------------------------------------------------------------------


def write_license_manifest(output_path: Path) -> None:
    """
    Write a machine-readable JSON manifest of all registered model licences
    to `output_path`.

    Called by the CLI's `karaoke licenses` subcommand and by the packaging
    phase (Phase 11) to verify THIRD_PARTY_LICENSES.md is current.

    The human-readable THIRD_PARTY_LICENSES.md is maintained manually;
    this manifest is a machine-checkable companion.
    """
    manifest = [
        {
            "name": info.name,
            "display_name": info.display_name,
            "stage": info.stage,
            "license_spdx": info.license_spdx,
            "license_url": info.license_url,
            "is_commercial_ok": info.is_commercial_ok,
        }
        for info in _REGISTRY.values()
    ]
    output_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info("Licence manifest written to %s.", output_path)
