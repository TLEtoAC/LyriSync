"""Measure a local karaoke job, optionally against human-annotated word boundaries."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from uuid import UUID, uuid4

from karaoke.config import get_settings
from karaoke.domain.types import Language
from karaoke.jobs.store import create_job_dir, job_path, read_state, write_json
from karaoke.models_registry import MMS_REVISION
from karaoke.pipeline import run_pipeline


def _version(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def _alignment_report(job: Path, reference: Path | None) -> dict[str, object]:
    lines = json.loads((job / "alignment.json").read_text(encoding="utf-8"))
    words = {
        (word["line_index"], word["word_index"]): word for line in lines for word in line["words"]
    }
    report: dict[str, object] = {
        "words": len(words),
        "flagged": sum(word["is_flagged"] for word in words.values()),
    }
    if reference is None:
        return report
    annotated = json.loads(reference.read_text(encoding="utf-8"))
    reference_keys = [(word["line_index"], word["word_index"]) for word in annotated]
    if len(reference_keys) != len(set(reference_keys)):
        raise ValueError("The timing reference contains duplicate word IDs.")
    errors: dict[str, list[float]] = {"start": [], "end": []}
    for key, expected in zip(reference_keys, annotated, strict=True):
        if key in words:
            for boundary, differences in errors.items():
                differences.append(abs(words[key][boundary] - expected[boundary]) * 1000)

    report["annotated_words"] = len(reference_keys)
    report["matched_words"] = len(errors["start"])
    for boundary, differences in errors.items():
        if differences:
            p90 = sorted(differences)[(len(differences) * 9 + 9) // 10 - 1]
            report[f"median_{boundary}_error_ms"] = round(statistics.median(differences), 2)
            report[f"p90_{boundary}_error_ms"] = round(p90, 2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("lyrics", type=Path)
    parser.add_argument("--lang", required=True, type=Language, choices=list(Language))
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--resume", type=UUID, help="Re-run an existing job to measure resume.")
    parser.add_argument(
        "--reference", type=Path, help="JSON list of manually annotated word times."
    )
    args = parser.parse_args()
    settings = get_settings()
    if args.reference is not None and settings.fast_fake_mode:
        parser.error("A timing reference requires real alignment.")
    if args.resume is None:
        identifier = uuid4()
        folder = create_job_dir(identifier)
    else:
        identifier = args.resume
        read_state(identifier)
        folder = job_path(identifier)

    durations: dict[str, float] = {}
    start = time.perf_counter()
    previous_time = start
    previous_stage = "setup"

    def track(stage: str, _progress: float) -> None:
        nonlocal previous_stage, previous_time
        now = time.perf_counter()
        durations[previous_stage] = round(now - previous_time, 4)
        previous_stage, previous_time = stage, now

    video = run_pipeline(folder, args.audio, args.lyrics, args.lang, progress_callback=track)
    elapsed = time.perf_counter() - start
    state = read_state(identifier)
    duration = state["duration_seconds"]
    write_json(
        args.report,
        {
            "job_id": str(identifier),
            "mode": "synthetic" if settings.fast_fake_mode else "real_models",
            "resume": args.resume is not None,
            "platform": platform.platform(),
            "python": platform.python_version(),
            "models": {"separation": settings.separator_model, "alignment_revision": MMS_REVISION},
            "packages": {
                name: _version(name) for name in ("torch", "demucs", "ctc-forced-aligner")
            },
            "language": args.lang.value,
            "audio_seconds": round(duration, 4),
            "elapsed_seconds": round(elapsed, 4),
            "wall_time_per_audio_second": round(elapsed / duration, 4),
            "stage_seconds": durations,
            "alignment": _alignment_report(folder, args.reference),
            "output_bytes": video.stat().st_size,
        },
    )
    print(args.report.resolve())


if __name__ == "__main__":
    main()
