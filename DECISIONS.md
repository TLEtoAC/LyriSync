# DECISIONS.md — Karaoke Forge Architecture Decision Records

Each ADR follows the format: **Context / Decision / Alternatives considered / Consequences**.

---

## ADR-01: Original script is alignment source of truth; romanization is display-only

**Phase:** 0 (baseline)
**Status:** Accepted

**Context:**
The pipeline must produce accurate word-level timestamps for Malayalam and Hindi lyrics.
The CTC forced aligner (ctc-forced-aligner) works directly on the original Indic script
(Malayalam / Devanagari) with its built-in `romanize=True` parameter, which performs
internal transliteration for the acoustic model.  Romanizing the text ourselves before
alignment would lose grapheme-cluster boundary information and risk misaligning conjuncts.

**Decision:**
- Alignment is always performed on the **original script** text.
- The romanized (Latin) form is generated **after** alignment, applied word-by-word so
  timestamps remain attached to their source words.
- The romanized text is a **display label** only.  It never feeds back into the aligner.

**Alternatives considered:**
- Romanize first, then align: rejected because (a) romanization schemes are lossy and (b)
  the aligner's internal handling of Indic scripts is better tested than any external
  transliterator → aligner pipeline.
- Align using romanized text, map back to original: too fragile; tokenization may differ.

**Consequences:**
- `stages/alignment.py` receives `LyricLine` objects in original script.
- `stages/transliteration.py` receives `AlignedWord` objects and returns `RomanizedWord`.
- Stage order is fixed: alignment → transliteration (never transliteration → alignment).

---

## ADR-02: Per-word transliteration to keep timestamps attached

**Phase:** 0
**Status:** Accepted

**Context:**
If we transliterate an entire lyric line at once, the word boundaries in the output may
not map 1-to-1 with the word boundaries from the aligner.  Schwa deletion and conjunct
ligatures can change word-token boundaries.

**Decision:**
Transliterate each **word individually** (`AlignedWord.text → RomanizedWord.display_text`).
The timestamp pair `(start, end)` and the `(line_index, word_index)` are copied verbatim
from `AlignedWord` to `RomanizedWord`.

**Alternatives considered:**
- Line-level transliteration: rejected; alignment boundary mismatch is unavoidable.

**Consequences:**
- `stages/transliteration.py` iterates `AlignedWord` objects, not lines.
- Schwa deletion and other multi-codepoint phenomena must be handled per word,
  not by context from adjacent words.  Phase 5 evaluation will assess whether
  per-word schwa deletion is accurate enough (see DECISIONS.md ADR-11, Phase 5).

---

## ADR-03: Separator — Demucs `htdemucs_ft` default; `Separator` interface for swapping

**Phase:** 0
**Status:** Accepted (Roformer alternative deferred to Phase 2 evaluation)

**Context:**
Vocal separation quality directly affects alignment quality.  Several models exist:
Demucs (Meta, MIT code licence), Roformer/BS-RoFormer (various), Spleeter (Deezer, MIT).
The user wants CPU fallback for contributors without a GPU.

**Decision:**
- Default model: `htdemucs_ft` via the `demucs` Python API.
- Stage module: `stages/separation.py` implements a `Separator` abstract interface so
  the backend can be swapped in config without changing call sites.
- Roformer via `audio-separator`: evaluate in Phase 2; adopt if it clears the licence
  and API stability checks.

**Alternatives considered:**
- Spleeter: older, lower quality; rejected.
- Cloud-based separation APIs: violates the "no cloud APIs required" constraint.

**Consequences:**
- `KARAOKE_SEPARATOR_MODEL=htdemucs_ft` in `config.py`.
- `models_registry.py` entry for `htdemucs_ft` with MIT licence.
- Phase 2 evaluation decision will be recorded here as an amendment.

---

## ADR-04: Aligner — `ctc-forced-aligner` with MMS Wav2Vec2 weights

**Phase:** 0
**Status:** Accepted (licence warning required)

**Context:**
Forced alignment needs per-word timestamps from the original Indic script.
Options: ctc-forced-aligner (MMS weights, CC-BY-NC-4.0), WhisperX (word timestamps from
Whisper, unreliable on sung audio), Montreal Forced Aligner (C++ binary, complex setup).

**Decision:**
Use `ctc-forced-aligner` with MMS Wav2Vec2 weights.  The CC-BY-NC-4.0 licence means:
- A runtime licence notice is printed at first model use (see `models_registry.py`).
- `THIRD_PARTY_LICENSES.md` documents the licence.
- Users who need commercial use must source an alternative model.

**Alternatives considered:**
- WhisperX word timestamps: segment-level timestamps, not word-level; unreliable on sung audio.
- Montreal Forced Aligner: requires a C++ binary and trained acoustic model per language;
  higher setup complexity; rejected for V1 simplicity.

**Consequences:**
- `stages/alignment.py` calls `ctc_forced_aligner` with ISO 639-3 codes (`mal`, `hin`).
- Scores below `aligner_low_score_threshold` (default 0.70) are flagged.
- **Non-commercial restriction is non-negotiable in V1.** Recorded in README legal notice.

---

## ADR-05: `\kf` timing computed from absolute word times (no cumulative rounding drift)

**Phase:** 0
**Status:** Accepted

**Context:**
ASS karaoke tags use `\kf<n>` where `<n>` is in centiseconds.  Naively converting
per-word durations to centiseconds and summing them causes rounding errors to accumulate
across a line, causing the highlight to drift by hundreds of milliseconds by the end
of a long line.

**Decision:**
Compute each `\kf` duration as:
```
kf_centiseconds = round(word.end * 100) - round(word.start * 100)
```
(i.e., round absolute start and end times independently, then subtract).
Never compute `\kf` by rounding `word.end - word.start` (that is the naive approach
that accumulates drift).  Use libass's `\kt` tag to place each word at its rounded onset relative to the event.
This preserves the lead-in and inter-word gaps.

**Alternatives considered:**
- Summing rounded durations: rejected; documented in this ADR as the specific anti-pattern.
- Floating-point centisecond accumulator: more complex with no additional accuracy benefit.

**Consequences:**
- `stages/subtitles.py` follows this formula exactly.
- The unit test `test_subtitles.py::test_kf_no_drift` verifies each word starts and ends at its independently rounded timestamp.

---

## ADR-06: RQ + single-concurrency worker; filesystem job store; no database in V1

**Phase:** 0
**Status:** Accepted

**Context:**
Heavy ML stages (separation: 1–5 min; alignment: 30–90 s) cannot run inside a web
request handler.  The simplest reliable queueing option that works without a full
database is Redis Queue (RQ).

**Decision:**
- **Queue:** Redis + RQ.  Worker concurrency = 1 per GPU.
- **Job store:** one directory per job under `settings.jobs_dir`, named by UUID.
  `state.json` is the single source of truth, written atomically via `os.replace`.
- **No database in V1:** adding PostgreSQL would require migrations, connection pooling,
  and infrastructure not justified for a single-user tool.

**Alternatives considered:**
- Celery: more features but heavier; RQ is simpler and sufficient.
- SQLite: stateful; `os.replace` atomicity is simpler and crash-safe.
- In-process asyncio background tasks: blocked request handlers; not crash-resilient.

**Consequences:**
- `jobs/store.py` manages directories and atomic JSON writes.
- `jobs/queue.py` wraps RQ enqueue/cancel/status.
- Two simultaneous job submissions are correct: they queue, not race.
- `docker/compose.yml` includes a `redis` service (Phase 11).

---

## ADR-07: No hard-coded paths, ports, model names, or fonts

**Phase:** 0
**Status:** Accepted

**Context:**
Hard-coded values make Docker deployment, CI, and contributor onboarding fragile.

**Decision:**
Every tuneable value lives in `config.py` as a `Settings` field with an environment
variable override.  Stage modules read settings via `get_settings()`.

**Consequences:**
- Zero occurrences of hard-coded paths in stage or API modules (enforced by code review).
- `KARAOKE_*` environment variables documented in `DOCUMENTATION.md § Configuration`.

---

## ADR-08: Malayalam ASR deferred to post-V1

**Phase:** 0
**Status:** Accepted

**Context:**
OpenAI Whisper performs poorly on sung Malayalam (high word error rate, frequent
hallucinations on music).  AI4Bharat and other Malayalam ASR models are either
research-grade or not fine-tuned on sung audio.  Requiring a user to paste lyrics
is a good V1 UX because the user has the lyrics on screen/lyric booklet.

**Decision:**
- Malayalam: lyrics are always user-supplied in V1.  No auto-transcription.
- Hindi: optional draft transcription via faster-whisper is available in Phase 10,
  presented as a **draft** the user must review.  Auto-run is disabled when lyrics
  are already supplied.

**Consequences:**
- UI shows "Paste your lyrics" (not an ASR button) for Malayalam.
- Phase 10 is gated behind `KARAOKE_ENABLE_ASR_ASSIST=true`.

---

## ADR-09: `shell=False` for all FFmpeg subprocess calls; internally generated filenames

**Phase:** 0
**Status:** Accepted

**Context:**
User-supplied filenames passed to `shell=True` subprocess calls are a command-injection
vector.

**Decision:**
- All FFmpeg calls use `subprocess.run([...], shell=False)` with an argument list.
- Uploaded files are saved with a generated name (`input.<original_extension>`) inside
  the job directory; the original filename is stored in `state.json` for display only.
- User-supplied filenames never appear in subprocess argument lists.

**Consequences:**
- `stages/media.py` saves the upload as `input.<ext>`.
- FFmpeg output paths are `<job_dir>/vocals.wav`, `<job_dir>/instrumental.wav`, etc.
- Subprocess calls are audited by Red Team each phase.

---

## ADR-10: Model licence handling — runtime download, notice, `THIRD_PARTY_LICENSES.md`

**Phase:** 0
**Status:** Accepted

**Context:**
Bundling model weights in the Docker image or repo would (a) violate licence terms that
require attribution, (b) dramatically inflate image size, and (c) make it harder to
update models independently.

**Decision:**
- Weights are **never** in the repo or Docker image.
- Each model is downloaded at first use by the library's own download API.
- `models_registry.py` prints a one-time licence notice (prominent for CC-BY-NC models).
- `THIRD_PARTY_LICENSES.md` is maintained manually with full licence text references.
- Phase 11 adds a machine-readable manifest and verification step.

**Consequences:**
- First run requires internet access; a clear error guides the user if unavailable.
- `ModelDownloadError` is raised with instructions when download fails.

---

## ADR-11 — Romanization scheme

Phase 5 uses IAST through `indic-transliteration`, with display rules for long vowels, Malayalam chillu letters and ഴ, and Hindi word-final inherent schwa. IAST provided readable intermediate output for the fixture words. ITRANS and Harvard-Kyoto use capital letters and symbols to distinguish several of the same sounds. The fixture suite checks the chosen display spelling. It does not measure pronunciation accuracy.

The adapter uses the stable word ID for display overrides and preserves alignment timing. Medial Hindi schwa and pronunciation exceptions may need a display edit. IndicXlit remains a possible alternative if a future evaluation shows enough improvement to justify another model dependency.

See `backend/tests/fixtures/romanization/golden.tsv` for the regression samples.
