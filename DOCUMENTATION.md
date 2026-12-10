# DOCUMENTATION.md — Karaoke Forge

> Updated every phase. Last updated: **Phase 0**.

---

## 1. Project overview

**Karaoke Forge** generates karaoke videos with word-by-word highlighting for Malayalam and Hindi songs.

**Core pipeline:**
1. Separate vocals from the instrumental stem (Demucs).
2. Force-align user-supplied lyrics (original Indic script) to the vocal audio (ctc-forced-aligner).
3. Transliterate each word to romanized English letters.
4. Render an MP4 with the instrumental audio and ASS-subtitle word-level karaoke highlights.

---

## 2. Tech stack

| Component | Library/Tool | Licence | Why chosen |
|-----------|-------------|---------|------------|
| Backend API | FastAPI + uvicorn | MIT / BSD-2 | Async, type-safe, great DX |
| Job queue | Redis + RQ | MIT / BSD-2 | Simple, persistent, no extra infra |
| Config | Pydantic Settings | MIT | Type-safe env-var config |
| Audio I/O | FFmpeg | LGPL | Industry standard; subprocess |
| Vocal separation | Demucs `htdemucs_ft` | MIT (code) | Best open-source quality |
| CTC alignment | ctc-forced-aligner + MMS | CC-BY-NC-4.0 (weights) | Best Indic-script coverage |
| Transliteration | indic-transliteration | MIT | Active library, broad scheme support |
| Unicode regex | `regex` (PyPI) | Apache-2.0 | `\X` grapheme cluster support |
| CLI | Typer + Rich | MIT | Simple, type-annotated |
| Frontend | React + Vite | MIT | Fast HMR, broad ecosystem |
| In-browser ASS preview | JASSUB | LGPL | Native ASS rendering in JS |
| Containerisation | Docker + Compose | Apache-2.0 | Standard deployment |

---

## 3. Prerequisites

- Python 3.11+
- FFmpeg (with `libass` for subtitle rendering) — `brew install ffmpeg` / `apt install ffmpeg`
- Redis 7+ — `brew install redis` / `apt install redis-server`
- (Optional) CUDA-capable GPU with CUDA 12+

---

## 4. Setup — CPU (development)

```bash
git clone <repo> karaoke-forge
cd karaoke-forge/backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[cpu,dev]"
karaoke --help                   # should print the CLI help
karaoke check                    # startup self-check
```

---

## 5. Setup — GPU

```bash
pip install -e ".[gpu,dev]"
# Torch with CUDA is pulled in; ensure your CUDA version matches torch's requirement.
```

---

## 6. Configuration reference

All settings are in `karaoke/config.py`.  Override with `KARAOKE_<SETTING_NAME>=<value>`.

| Setting | Default | Description |
|---------|---------|-------------|
| `KARAOKE_JOBS_DIR` | `jobs` | Root dir for per-job directories |
| `KARAOKE_MODELS_DIR` | `models` | Model weight cache directory |
| `KARAOKE_FONTS_DIR` | `fonts` | Fonts for libass |
| `KARAOKE_MAX_UPLOAD_SIZE_MB` | `500` | Max upload in MB |
| `KARAOKE_MAX_AUDIO_DURATION_SECONDS` | `600` | Max duration |
| `KARAOKE_SEPARATOR_MODEL` | `htdemucs_ft` | Demucs model |
| `KARAOKE_SEPARATOR_DEVICE` | `auto` | `cuda`/`cpu`/`auto` |
| `KARAOKE_ALIGNER_LOW_SCORE_THRESHOLD` | `0.70` | Flag threshold |
| `KARAOKE_REDIS_URL` | `redis://localhost:6379/0` | Redis URL |
| `KARAOKE_ENABLE_ASR_ASSIST` | `false` | Hindi draft ASR (Phase 10) |
| `KARAOKE_FAST_FAKE_MODE` | `false` | Stub ML stages for CI |

Full list: see `karaoke/config.py`.

---

## 7. Running

### CLI (Phase 7+)
```bash
karaoke run song.mp3 lyrics.txt --lang ml -o song_karaoke.mp4
```

### API + worker
```bash
redis-server &
rq worker karaoke &
uvicorn karaoke.api.app:app --reload
```

### Docker (Phase 11)
```bash
docker compose -f docker/compose.yml up
```

---

## 8. Module reference

| Module | Phase | Responsibility |
|--------|-------|----------------|
| `config.py` | 0 | Typed settings singleton |
| `errors.py` | 0 | Error hierarchy |
| `models_registry.py` | 0 | Model download & licence manifest |
| `domain/types.py` | 0 | Core dataclasses |
| `domain/scripts.py` | 3 | Script detection, NFC, grapheme split |
| `stages/media.py` | 1 | FFmpeg audio extraction/validation |
| `stages/separation.py` | 2 | Demucs vocal separation |
| `stages/lyrics.py` | 3 | Lyric normalization and word splitting |
| `stages/alignment.py` | 4 | CTC forced alignment |
| `stages/transliteration.py` | 5 | Romanization per word |
| `stages/subtitles.py` | 6 | ASS generation with `\kf` |
| `stages/render.py` | 7 | FFmpeg compose to MP4 |
| `stages/asr_assist.py` | 10 | Hindi draft transcription (optional) |
| `pipeline.py` | 7 | Stage orchestration, resume logic |
| `jobs/store.py` | 1 | Atomic job directory / state.json |
| `jobs/queue.py` | 8 | RQ enqueue/cancel/status |
| `jobs/worker.py` | 8 | Worker entrypoint |
| `api/app.py` | 8 | FastAPI factory |
| `api/routes_jobs.py` | 8 | HTTP routes |
| `api/schemas.py` | 8 | Request/response models |
| `cli.py` | 0/7 | CLI entry point |

---

## 9. API contract (Phase 8+)

_Full contract will be documented here in Phase 8._

---

## 10. Romanization schemes (Phase 5+)

_Chosen schemes and golden-word-list evaluation results will be documented here in Phase 5._

---

## 11. Troubleshooting

See `LEARN.md § "If X breaks, look at Y"` for a debugging index.

---

## 12. Legal notice

Karaoke Forge processes audio and lyrics files locally on your machine.
**You are responsible for having the rights to process any song or lyrics you upload.**
The tool ships no songs, lyrics, or model weights.
Model weights are downloaded at first run; see `THIRD_PARTY_LICENSES.md` for their licences.
The MMS aligner weights are licensed **CC-BY-NC-4.0 (non-commercial use only)**.
