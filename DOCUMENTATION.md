# Karaoke Forge setup and operation

Karaoke Forge turns audio or video and supplied original-script Malayalam or
Hindi lyrics into an H.264/AAC MP4. The CLI and Redis worker use the same pipeline.

## Local prerequisites

- Python 3.11 or 3.12, Git, and a C++ compiler for the pinned CTC extension.
- FFmpeg with libass, ffprobe, fontconfig, and a Noto Sans TTF for the default
  subtitle style. On macOS, install `ffmpeg-full` and prepend its `bin` directory
  to PATH. On Debian/Ubuntu, install `ffmpeg fontconfig fonts-noto-core`.
- Redis 7+ and Node.js 24 for the web interface. The CLI runs independently.
- Several gigabytes of disk for the Python dependencies, downloaded model weights,
  and job artifacts. Production jobs write three stereo WAVs plus the video.

Create and activate a virtual environment in `backend/`, then run
`pip install -e '.[cpu]'`. On Linux, the
[PyTorch installer](https://pytorch.org/get-started/locally/) supplies a matching
CPU or CUDA build for your hardware before you install the relevant Forge extras.
The base `.[dev]` install supports the development suite and fake mode with FFmpeg.

Put the regular Noto Sans TTF in `backend/fonts/`. Alternatively set
`KARAOKE_FONTS_DIR` to the directory holding your selected font. Debian installs
Noto Sans under `/usr/share/fonts/truetype/noto`. Run `karaoke check` to verify
job storage, fonts, and FFmpeg.

## Generate and resume a CLI job

```bash
karaoke run song.mp4 lyrics.txt --lang ml -o song_karaoke.mp4
karaoke run song.mp4 lyrics.txt --lang ml -o song_karaoke.mp4 --resume JOB_ID
```

Use `hi` for Hindi. Use `--guide-vocal 0.15` to mix in a quiet vocal guide.
An existing output path requires `--overwrite` or a different filename. A job's
workspace contains its media, alignment, display lyrics, ASS track, MP4, and
completion state. Review flagged timings before using the video. The current
score is a heuristic derived from model emissions.

Model weights download on the first run and cache under `KARAOKE_MODELS_DIR`.
If the Hub's Xet transport fails, retry with `HF_HUB_DISABLE_XET=1` to use the
HTTP transfer. If your machine is slow, select the single-checkpoint
`KARAOKE_SEPARATOR_MODEL=htdemucs`. `htdemucs_ft` is the default.

## Web and API

With Redis running, start `karaoke serve --host 127.0.0.1` and `karaoke worker`
in separate terminals from `backend/`. From `frontend/`, run `npm ci` and
`npm run dev`. Vite proxies API requests to `http://127.0.0.1:8000` by default.
Use `KARAOKE_API_URL` to change the proxy target.

| Method and path | Input or result |
|---|---|
| `POST /jobs` | Multipart `audio`, UTF-8 `lyrics`, `lang` (`ml` or `hi`), optional `guide_vocal` (0–1). Returns HTTP 202 and job state. |
| `GET /jobs/{id}` | Status, active stage, completed stages, progress (0–1), and error details. |
| `GET /jobs/{id}/events` | Server-sent job snapshots. The stream closes at a terminal state. |
| `POST /jobs/{id}/cancel` | Cancels a pending job or requests cancellation of an active job. |
| `GET /jobs/{id}/lyrics` | Completed lyrics grouped by line with word IDs, times, display text, and flags. |
| `PATCH /jobs/{id}/lyrics` | Updates a finished job with `{"words":[{"line_index":0,"word_index":1,"text":"hello"}]}`. Send both `start` and `end` (seconds) to edit timing. The worker rerenders the current job. |
| `GET /jobs/{id}/download` | Completed MP4 with byte ranges. Append `?inline=true` for preview. |
| `GET /health` | API liveness. |

Redis tracks dispatch. The filesystem tracks inputs, job state, and outputs.
The cancel marker interrupts FFmpeg and is checked before and after ML stages.
Keep the service on a trusted local network or loopback. Treat job IDs as
private. Back up or remove job directories through normal local storage
management. `KARAOKE_JOB_TTL_SECONDS` limits Redis result retention.

## Optional Hindi draft transcription

```bash
pip install -e '.[asr]'
KARAOKE_ENABLE_ASR_ASSIST=true karaoke transcribe hindi.mp3 -o hindi-draft.txt
```

The command uses the multilingual Whisper medium checkpoint on CPU. Review the
draft and save the corrected text before running the karaoke pipeline. Phase 10
supports Hindi drafts. Malayalam jobs require supplied lyrics.

## Docker Compose

From the repository root:

```bash
docker compose -f docker/compose.yml up --build -d
docker compose -f docker/compose.yml logs -f api worker
```

Open `http://127.0.0.1:8080`. Compose binds the web service to loopback and keeps
Redis and the API on its private network. Named volumes retain jobs, model
weights, and the Redis queue. Use `KARAOKE_WEB_PORT` to select a different host
port. The default image builds the CPU model dependencies. Set
`KARAOKE_EXTRAS=cpu,asr` when building to include optional transcription.

For a lightweight local stack check, use
`KARAOKE_EXTRAS=dev KARAOKE_FAST_FAKE_MODE=true` when building and starting
Compose. This mode produces an unseparated backing track and synthetic timings
and carries a visible test-mode marker in the web interface.

## Configuration

All settings use the `KARAOKE_` prefix and can also be set in an untracked
`.env` in the backend working directory.

| Variable | Default |
|---|---|
| `KARAOKE_JOBS_DIR` | `jobs` |
| `KARAOKE_MODELS_DIR` | `models` |
| `KARAOKE_FONTS_DIR` | `fonts` |
| `KARAOKE_KARAOKE_FONT_NAME` | `Noto Sans` |
| `KARAOKE_MAX_UPLOAD_SIZE_MB` | 500 MiB |
| `KARAOKE_MAX_AUDIO_DURATION_SECONDS` | 600 seconds |
| `KARAOKE_CPU_DURATION_CAP_SECONDS` | 300 seconds |
| `KARAOKE_SEPARATOR_MODEL` | `htdemucs_ft` |
| `KARAOKE_SEPARATOR_DEVICE`, `KARAOKE_ALIGNER_DEVICE` | `auto` (CUDA when available, CPU otherwise) |
| `KARAOKE_ALIGNER_LOW_SCORE_THRESHOLD` | 0.70 |
| `KARAOKE_OUTPUT_VIDEO_RESOLUTION` | `1920x1080` |
| `KARAOKE_REDIS_URL` | `redis://localhost:6379/0` |
| `KARAOKE_ENABLE_ASR_ASSIST`, `KARAOKE_FAST_FAKE_MODE` | `false` |

See [config.py](backend/karaoke/config.py) for the remaining fields. See
[Benchmark Karaoke Forge](benchmark/README.md) for timings and a format for
independently annotated validation clips. See [Third-party licenses](THIRD_PARTY_LICENSES.md)
for the model, software, and font inventory.
