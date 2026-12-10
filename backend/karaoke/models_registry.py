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

import hashlib
import json
import logging
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.request import urlopen

from filelock import FileLock, Timeout

from karaoke.config import Settings, get_settings
from karaoke.errors import ModelDownloadError
from karaoke.jobs.store import atomic_output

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
        license_spdx="LicenseRef-Demucs-Scientific-Use",
        license_url="https://github.com/facebookresearch/demucs/issues/327",
        is_commercial_ok=False,
        download_note=(
            "Karaoke Forge downloads and checks the official weights on first run. "
            "Ensure you have an internet connection the first time the separation "
            "stage runs. Weights are cached in the models_dir configured in config.py."
        ),
    ),
    "htdemucs": ModelInfo(
        name="htdemucs",
        display_name="Demucs htdemucs (single-model vocal/instrumental separation)",
        stage="separation",
        license_spdx="LicenseRef-Demucs-Scientific-Use",
        license_url="https://github.com/facebookresearch/demucs/issues/327",
        is_commercial_ok=False,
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
            "Karaoke Forge downloads a pinned revision of the MMS weights on first use. "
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
            "Karaoke Forge downloads a pinned revision of the Whisper weights on first use. "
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


DEMUCS_CHECKPOINTS = {
    "htdemucs": ("955717e8-8726e21a.th",),
    "htdemucs_ft": (
        "f7e0c4bc-ba3fe64a.th",
        "d12395a8-e57c48e6.th",
        "92cfc3b6-ef3bcb9c.th",
        "04573f0d-f3cf25b2.th",
    ),
}
_DEMUCS_SHA256 = {
    "955717e8-8726e21a.th": "8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4",
    "f7e0c4bc-ba3fe64a.th": "ba3fe64ae8ef66ac9a4857222ce48efbdc5eb3ad375cb79dd13debee5aaa4066",
    "d12395a8-e57c48e6.th": "e57c48e6b0e38af4f7118d7bd08c49f0a0c0edf7d09143bdd902ea0d237303e6",
    "92cfc3b6-ef3bcb9c.th": "ef3bcb9c8b40d14ae5d51b6db2587339cc12c6b77c0be151ce6d69002e087bf2",
    "04573f0d-f3cf25b2.th": "f3cf25b222c4eed7cd49dd8b2c9597d50c18bd154090f7b919cfa5f93cf22c49",
}
DEMUCS_URL = "https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/"

MMS_REPOSITORY = "MahmoudAshraf/mms-300m-1130-forced-aligner"
MMS_REVISION = "49402e9577b1158620820667c218cd494cc44486"
MMS_FILES = (
    "config.json",
    "model.safetensors",
    "preprocessor_config.json",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.json",
)


WHISPER_REPOSITORY = "Systran/faster-whisper-medium"
WHISPER_REVISION = "08e178d48790749d25932bbc082711ddcfdfbc4f"
WHISPER_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")

_HUB_MODELS = {
    "mms-aligner": (MMS_REPOSITORY, MMS_REVISION, MMS_FILES),
    "faster-whisper-medium": (WHISPER_REPOSITORY, WHISPER_REVISION, WHISPER_FILES),
}


def _hub_snapshot(name: str, cache_dir: Path) -> Path:
    try:
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import LocalEntryNotFoundError
    except ImportError as exc:
        raise ModelDownloadError(
            name, "Install the alignment or asr extra for this model."
        ) from exc

    repository, revision, filenames = _HUB_MODELS[name]
    try:
        try:
            local = Path(
                snapshot_download(
                    repository,
                    revision=revision,
                    cache_dir=cache_dir,
                    local_files_only=True,
                    allow_patterns=list(filenames),
                )
            )
            if all((local / filename).is_file() for filename in filenames):
                return local
        except LocalEntryNotFoundError:
            pass
        return Path(
            snapshot_download(
                repository, revision=revision, cache_dir=cache_dir, allow_patterns=list(filenames)
            )
        )
    except Exception as exc:
        raise ModelDownloadError(name, str(exc)) from exc


def _valid_checkpoint(path: Path, checksum: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == checksum


def _ensure_demucs(name: str, cache_dir: Path) -> None:
    checkpoints = DEMUCS_CHECKPOINTS[name]
    with FileLock(str(cache_dir / ".lock"), timeout=600):
        for filename in checkpoints:
            output = cache_dir / filename
            checksum = _DEMUCS_SHA256[filename]
            if _valid_checkpoint(output, checksum):
                continue
            logger.info("Downloading Demucs checkpoint %s", filename)
            with atomic_output(output) as temporary:
                with urlopen(DEMUCS_URL + filename, timeout=90) as response:
                    with temporary.open("wb") as stream:
                        shutil.copyfileobj(response, stream)
                if not _valid_checkpoint(temporary, checksum):
                    raise ValueError(f"Checksum mismatch for {filename}.")

        models = [filename.split("-")[0] for filename in checkpoints]
        manifest = f"models: {json.dumps(models)}\n"
        if name == "htdemucs_ft":
            manifest += "weights: [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]\n"
        with atomic_output(cache_dir / f"{name}.yaml") as temporary:
            temporary.write_text(manifest, encoding="utf-8")


def ensure_model(name: str, *, settings: Settings | None = None) -> Path:
    """Prepare the local cache for a registered model."""
    info = get_model_info(name)
    settings = settings or get_settings()
    cache_dir = (settings.models_dir / name).resolve()
    try:
        cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if name in DEMUCS_CHECKPOINTS:
            if not (cache_dir / ".downloaded").is_file():
                _print_license_notice(info)
            _ensure_demucs(name, cache_dir)
            mark_model_downloaded(name, settings=settings)
        elif name in _HUB_MODELS:
            if not (cache_dir / ".downloaded").is_file():
                _print_license_notice(info)
            snapshot = _hub_snapshot(name, cache_dir)
            mark_model_downloaded(name, settings=settings)
            return snapshot
    except (OSError, ValueError, Timeout) as exc:
        raise ModelDownloadError(name, str(exc)) from exc
    return cache_dir


def mark_model_downloaded(name: str, *, settings: Settings | None = None) -> None:
    """Record a successful library-managed model download for the license notice."""
    get_model_info(name)
    settings = settings or get_settings()
    cache_dir = (settings.models_dir / name).resolve()
    cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    with atomic_output(cache_dir / ".downloaded"):
        pass


def _print_license_notice(info: ModelInfo) -> None:
    if not info.is_commercial_ok:
        print(
            f"Model weights: {info.display_name} ({info.license_spdx})\n{info.license_url}",
            file=sys.stderr,
        )
    else:
        logger.info("Using model '%s' (licence: %s).", info.display_name, info.license_spdx)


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
            "weights": (
                {
                    "repository": _HUB_MODELS[info.name][0],
                    "revision": _HUB_MODELS[info.name][1],
                    "files": _HUB_MODELS[info.name][2],
                }
                if info.name in _HUB_MODELS
                else {
                    "source": DEMUCS_URL,
                    "files": DEMUCS_CHECKPOINTS[info.name],
                    "sha256": {
                        filename: _DEMUCS_SHA256[filename]
                        for filename in DEMUCS_CHECKPOINTS[info.name]
                    },
                }
            ),
        }
        for info in _REGISTRY.values()
    ]
    output_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info("Licence manifest written to %s.", output_path)
