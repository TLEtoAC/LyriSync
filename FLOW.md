# FLOW.md — Karaoke Forge System Flow

> Updated every phase. Last updated: **Phase 0**.

---

## 1. Startup sequence

```
1. Process starts (CLI, uvicorn API, or RQ worker).
2. karaoke/config.py: get_settings() reads env vars / .env → Settings singleton.
3. jobs_dir is created if missing.
4. [Phase 7+] render.py startup self-check: renders a test frame, fails loudly if font missing.
5. [Phase 2+] models_registry.py: ensure_model() checks cache; prints licence notice on first use.
6. [API] FastAPI app is registered; /health endpoint is live.
7. [Worker] RQ worker connects to Redis; waits for jobs on the configured queue.
```

---

## 2. Full job cycle (Phase 7+ — stages 1–7 wired)

```mermaid
flowchart LR
    A[Upload audio/video + lyrics + language] --> B[media: FFmpeg extract to WAV]
    B --> C[separation: Demucs]
    C --> V[vocals.wav]
    C --> I[instrumental.wav]
    L[lyrics: normalize NFC, split lines/words] --> D
    V --> D[alignment: ctc-forced-aligner]
    D --> E[transliteration: per word, keep timestamps]
    E --> R[review in UI: edit text, fix low-confidence words]
    R --> F[subtitles: build ASS with kf tags]
    F --> G[render: FFmpeg ass filter + instrumental audio]
    I --> G
    G --> H[song_karaoke.mp4]
```

### Stage-by-stage detail

| # | Stage | Input | Output | Key constraint |
|---|-------|-------|--------|----------------|
| 1 | **media** | audio/video file | `audio.wav` (44.1 kHz stereo) | shell=False, duration/size limits |
| 2 | **separation** | `audio.wav` | `vocals.wav`, `instrumental.wav` | Model loaded then freed; idempotent |
| 3 | **lyrics** | lyrics text file | `list[LyricLine]` | NFC, ZWJ/ZWNJ safe, grapheme-cluster aware |
| 4 | **alignment** | `vocals.wav` + `list[LyricLine]` | `alignment.json` (`list[AlignedWord]`) | Original script, per-word scores, flagging |
| 5 | **transliteration** | `list[AlignedWord]` | `list[RomanizedWord]` | Per-word, Latin passthrough, user overrides |
| 6 | **subtitles** | `list[RomanizedLine]` | `karaoke.ass` | Absolute-time `\kf`, lead-in/tail |
| 7 | **render** | `karaoke.ass` + `instrumental.wav` | `song_karaoke.mp4` | shell=False, font self-check |

---

## 3. API request / response path (Phase 8+)

```
POST /jobs              Upload audio + lyrics → creates job dir → enqueues RQ job → returns {job_id}
GET  /jobs/{id}         Read state.json → return current status + stage completions
GET  /jobs/{id}/events  SSE stream: worker emits stage_start / progress / stage_done / error events
PATCH /jobs/{id}/lyrics Edit romanized words → update overrides in state.json → re-queue render stage
POST /jobs/{id}/cancel  Set cancel flag in state.json → worker checks between stages → cleans up
GET  /jobs/{id}/download Stream the final MP4 file
```

---

## 4. Failure path

1. Stage raises `KaraokeUserError` or `KaraokeInternalError`.
2. `pipeline.py` catches it and calls `store.write_state()` with:
   ```json
   {
     "status": "failed",
     "failed_stage": "alignment",
     "error": {
       "error_type": "AlignmentError",
       "message": "Aligner returned 0 words for 42 input words.",
       "stage": "alignment"
     }
   }
   ```
3. SSE endpoint emits an `error` event to the browser.
4. UI shows the failing stage, the message, and the hint (for user-fixable errors).
5. For user-fixable errors: user corrects input, re-submits from the failed stage.
6. For internal errors: user is asked to file a bug with the job ID.

---

## 5. Resume logic (Phase 1+)

Each stage checks whether its output artifacts already exist in the job directory
before running.  If they do, the stage logs "skipping (already complete)" and returns
immediately.  This means:
- Restarting a worker after a crash resumes from where it left off.
- Editing romanized text and re-rendering skips media/separation/alignment and
  runs only transliteration → subtitles → render.

---

## 6. Cancel flow (Phase 8+)

1. `POST /jobs/{id}/cancel` sets `state.json["cancel_requested"] = true`.
2. Worker checks this flag at the start of each stage and after each subprocess.
3. On detection: active subprocess is terminated (`proc.terminate()`), job dir is
   cleaned up (intermediate files removed), status set to `cancelled`.
4. No FFmpeg or Demucs processes are left orphaned.
