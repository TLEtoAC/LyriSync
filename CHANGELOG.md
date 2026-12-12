# CHANGELOG.md — Karaoke Forge

All notable changes to this project are documented here.
Format: `[Phase N | Date] Agent — Change description (why → DECISIONS.md ref)`

> **TODO/FIXME cross-references:** every `TODO(Phase N)` or `FIXME(Phase N)` tag in source
> code must have a corresponding entry in this file so nothing gets lost between phases.

---

## [Web update | 2026-12-12] — Review extracted lyrics

- Automatic transcription now pauses for user review before alignment/rendering.
- Save empty and wrong-script drafts so users can correct them, approve, or reject.
- Approval validates source-language lyrics and reuses existing media, stems, and
  transcription; rejection cancels the job. Review state survives page reloads.
- Added regression coverage for review, approval, rejection, duplicate approval,
  and Malayalam corrections after a wrong-script transcription.

## [Web update | 2026-12-11] — YouTube and automatic lyrics

- Added a YouTube-link source with queued yt-dlp downloads, canonical URL validation,
  size/duration/time limits, cancellation, and actionable errors for blocked videos.
- Added opt-in automatic lyrics for uploads and links using Whisper on separated
  vocals. The website enables this by default; pasted lyrics remain available.
- Added English alongside Malayalam/Hindi. Indic lyrics still render in English
  letters, with spelling/timing edits and cached rerenders.
- Included the YouTube JavaScript runtime and transcription dependencies in the
  default Docker build; expanded API, download, and transcription tests.

## [Phase 11 | 2026-12-11] — Packaging and Validation

- Added a local Docker Compose stack with isolated API, worker, Redis, and web services, persistent model and job volumes, and a CPU dependency constraints file.
- Added benchmark reports for runtime, resume, confidence flags, and independently annotated word boundaries.
- Expanded CI to cover the production frontend build, Compose validation, and backend integration, concurrency, and input limits. Recorded model and font provenance and documented setup.

## [Phase 10 | 2026-12-11] — Optional Hindi Draft Transcription

- `karaoke transcribe` uses a pinned Whisper medium checkpoint to produce a reviewable Hindi draft.
- The command is opt-in, uses the same bounded media decoder, and saves UTF-8 lyrics to a file or standard output.

## [Phase 9 | 2026-12-11] — Web Interface

- The React interface supports drag-and-drop upload, original-script lyrics, guide vocals, job progress and cancellation.
- The preview links to the timed word editor, including low-confidence flags, seek controls, timing edits, and MP4 download.

## [Phase 8 | 2026-12-11] — Redis Queue and Job API

- The API accepts multipart jobs, publishes state via status and SSE, and serves the final video with byte-range support.
- A separate RQ worker runs the shared pipeline. Pending jobs cancel immediately, active FFmpeg commands stop on cancellation, and model stages check cancellation at stage boundaries.
- Lyrics review accepts display and timing corrections and queues a rerender without recomputing verified stems and alignment.

## [Phase 7 | 2026-12-11] — Runnable Karaoke CLI

- `karaoke run` connects all seven stages, verifies the subtitle font, and exports an H.264/AAC MP4, with optional guide vocals.
- `--resume` checks stage fingerprints and output digests, reusing verified artifacts when their inputs have not changed.
- The integration suite checks actual rendered highlights and selective rerenders. Real-model smoke runs on synthetic Hindi and Malayalam speech exercised the full CLI.

## [Phase 6 | 2026-12-11] — Karaoke Subtitles

- ASS events use libass's absolute relative-onset tags and independently rounded word lengths.
- Subtitle generation preserves silent gaps, clips adjacent events to avoid overlay collisions, and escapes literal text.

## [Phase 5 | 2026-12-11] — Romanization

- Transliteration adapts IAST to Latin display text, with Malayalam chillu handling and conservative Hindi final schwa deletion.
- Latin words pass through, and per-word display overrides preserve source text and timing.

## [Phase 4 | 2026-12-11] — Forced Alignment

- Pinned the MMS checkpoint and aligner implementation. The cache uses the Safetensors model artifact.
- The adapter preserves word IDs and line breaks, checks the vocabulary and output cardinality, and flags suspect timings and low scores.
- The score is derived from model emissions. Its threshold is heuristic and has not been calibrated on sung audio.

## [Phase 3 | 2026-12-11] — Lyrics Parsing

- UTF-8 lyrics are NFC-normalized and split at grapheme boundaries, preserving Indic joiners, blank lines, and stable word IDs.
- Malayalam and Hindi require the selected original script while allowing Latin words within the lyrics.

## [Phase 2 | 2026-12-11] — Vocal Separation

- Demucs separates normalized audio into matched vocal and instrumental stems. The two stems use a shared gain when attenuation is needed.
- The configured model cache holds the official checkpoints. Downloads are verified against the upstream checksum identifiers and published atomically.
- `htdemucs_ft` remains the default. Set `KARAOKE_SEPARATOR_MODEL=htdemucs` to use a single checkpoint.

## [Phase 1 | 2026-12-11] — Media and Job Storage

- `karaoke media` validates a local media file and extracts the first audio track into 44.1 kHz stereo PCM WAV.
- The extractor bounds probe and decode time and verifies the decoded duration before publishing the WAV.
- The job store publishes state and artifacts through temporary files and atomic replacement.

## [Phase 0 | 2026-11-29] — Scaffold, Tooling, Documentation Skeleton

**Lead:** Packaging & Config Engineer + Architect (ADRs)
**Reviewer:** Red Team (pending — Phase 0 is the baseline; Red Team review begins Phase 1)

### Added
- **Repo layout:** `karaoke-forge/` with subdirectories matching the architecture
  diagram in FLOW.md: `backend/karaoke/{domain,stages,jobs,api}`, `frontend/`,
  `benchmark/`, `docker/`, `.github/workflows/`.
- **`pyproject.toml`:** full dependency list with per-dependency licence annotations;
  `[dev]`, `[gpu]`, `[cpu]`, `[asr]` extras; ruff, mypy, pytest config.
- **`karaoke/config.py`:** typed `Settings` via Pydantic `BaseSettings`; every setting
  has a description and environment-variable override; `get_settings()` cached with
  `@lru_cache`. (→ DECISIONS.md ADR-07: no hard-coded paths)
- **`karaoke/errors.py`:** two-tier error hierarchy (`KaraokeUserError` /
  `KaraokeInternalError`), stage-specific subclasses, `JobCancelledError`,
  `FontCheckError`, `ModelDownloadError`.
- **`karaoke/models_registry.py`:** `ModelInfo` dataclass, `_REGISTRY` with Demucs,
  MMS aligner, faster-whisper entries; `ensure_model()` and `mark_model_downloaded()`
  stubs; licence notice printer; JSON manifest writer.
  (→ DECISIONS.md ADR-10: model licence handling)
- **`karaoke/domain/types.py`:** `Language`, `JobStatus`, `LyricWord`, `LyricLine`,
  `AlignedWord`, `AlignedLine`, `RomanizedWord`, `RomanizedLine` dataclasses.
- **`karaoke/domain/scripts.py`:** stub with `Script` enum, `normalize_text`,
  `detect_script`, `grapheme_split` (all `TODO(Phase 3)`).
- **`karaoke/pipeline.py`:** stub `run_pipeline()` signature (`TODO(Phase 7)`).
- **`karaoke/stages/*.py`:** stubs for all 8 stage modules.
- **`karaoke/jobs/{store,queue,worker}.py`:** stubs (`TODO Phase 1/8`).
- **`karaoke/api/{app,routes_jobs,schemas}.py`:** minimal FastAPI app with `/health`;
  route stubs (`TODO Phase 8`).
- **`karaoke/cli.py`:** `karaoke --help`, `version`, `licenses`, `check`, `media`
  stub, `run` stub, `serve` stub.
- **`tests/unit/test_config.py`:** tests for defaults and env-override behaviour.
- **`tests/unit/test_errors.py`:** tests for error hierarchy and `to_dict()`.
- **`.github/workflows/ci.yml`:** lint (ruff), type-check (mypy), unit tests (pytest).
- **Five knowledge artifacts:** `CHANGELOG.md`, `DECISIONS.md`, `FLOW.md`,
  `DOCUMENTATION.md`, `LEARN.md` — all with initial content.
- **`README.md`**, **`LICENSE`** (MIT), **`THIRD_PARTY_LICENSES.md`** stub.

### TODOs logged (all cross-referenced to source)
| Tag | File | Phase |
|-----|------|-------|
| TODO(Phase 1) | `jobs/store.py` | 1 |
| TODO(Phase 2) | `models_registry.py` — Demucs download | 2 |
| TODO(Phase 3) | `domain/scripts.py` — normalize_text, detect_script, grapheme_split | 3 |
| TODO(Phase 4) | `models_registry.py` — MMS download | 4 |
| TODO(Phase 7) | `pipeline.py` — run_pipeline | 7 |
| TODO(Phase 7) | `cli.py` — font self-check in `check` | 7 |
| TODO(Phase 8) | `api/app.py` — routers, CORS, exception handlers | 8 |
| TODO(Phase 8) | `jobs/queue.py` — enqueue, cancel, status | 8 |
| TODO(Phase 10) | `models_registry.py` — faster-whisper download | 10 |

### ADRs recorded (Phase 0)
See DECISIONS.md for full ADR text:
- ADR-01: Original script is alignment source of truth; romanization is display-only.
- ADR-02: Per-word transliteration to keep timestamps attached.
- ADR-03: Separator choice — Demucs `htdemucs_ft` default.
- ADR-04: Aligner choice — `ctc-forced-aligner` with MMS weights.
- ADR-05: `\kf` timing computed from absolute times (no cumulative drift).
- ADR-06: RQ + single-concurrency worker; filesystem job store; no DB in V1.
- ADR-07: No hard-coded paths, ports, or model names — all via `config.py`.
- ADR-08: Why Malayalam ASR is deferred to post-V1.
- ADR-09: `shell=False` for all FFmpeg calls; internally generated filenames.
- ADR-10: Model licence handling — runtime download, notice, `THIRD_PARTY_LICENSES.md`.
