# Karaoke Forge setup and operation

Karaoke Forge turns uploaded media or a YouTube link into an H.264/AAC karaoke
MP4. Lyrics can be supplied or extracted from vocals in Malayalam, Hindi, or English. The CLI and Redis worker use the same pipeline.

## Local prerequisites

- Python 3.11 or 3.12, Git, and a C++ compiler for the pinned CTC extension.
- FFmpeg with libass, ffprobe, fontconfig, and a Noto Sans TTF for the default
  subtitle style. On macOS, install `ffmpeg-full` and prepend its `bin` directory
  to PATH. On Debian/Ubuntu, install `ffmpeg fontconfig fonts-noto-core`.
- Redis 7+ and Node.js 24 for the web interface. The CLI runs independently.
- Several gigabytes of disk for the Python dependencies, downloaded model weights,
  and job artifacts. Production jobs write three stereo WAVs plus the video.

Create and activate a virtual environment in `backend/`, then run
`pip install -e '.[cpu,asr]'`. On Linux, the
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

Use `hi` for Hindi or `en` for English. Use `--guide-vocal 0.15` to mix in a quiet vocal guide.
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
| `POST /jobs` | Multipart: exactly one of `audio` or `source_url` (YouTube video URL); `lang` (`ml`, `hi`, `en`); `auto_lyrics=true` to transcribe, otherwise UTF-8 `lyrics` is required. Optional `guide_vocal` (0–1). Returns HTTP 202. |
| `GET /jobs/{id}` | Status, active stage, completed stages, progress (0–1), and error details. |
| `GET /jobs/{id}/events` | Server-sent job snapshots. The stream closes at a terminal state. |
| `POST /jobs/{id}/cancel` | Cancels a pending job or requests cancellation of an active job. |
| `GET /jobs/{id}/lyrics` | Completed lyrics grouped by line with word IDs, times, display text, and flags. |
| `PATCH /jobs/{id}/lyrics` | Updates a finished job with `{"words":[{"line_index":0,"word_index":1,"text":"hello"}]}`. Send both `start` and `end` (seconds) to edit timing. The worker rerenders the current job. |
| `GET /jobs/{id}/download` | Completed MP4 with byte ranges. Append `?inline=true` for preview. |
| `GET /jobs/{id}/files/{artifact}` | Completed `vocals`, `instrumental`, `lyrics`, or `subtitles`. Audio supports ranges and `?inline=true`. |
| `GET /jobs/{id}/draft` | Draft text, selected language, and any script warning for a job awaiting review. |
| `POST /jobs/{id}/draft/approve` | JSON `{"lyrics":"corrected text"}` validates and approves the draft, then queues alignment/rendering. Use the cancel endpoint to reject. |
| `GET /health` | API liveness. |

Redis tracks dispatch. The filesystem tracks inputs, job state, and outputs.
The cancel marker interrupts FFmpeg and yt-dlp, is checked between transcription
segments, and is checked before and after other ML stages.
Keep the service on a trusted local network or loopback. Treat job IDs as
private. Back up or remove job directories through normal local storage
management. `KARAOKE_JOB_TTL_SECONDS` limits Redis result retention.

## YouTube and automatic lyrics

In the website, paste a YouTube video link, select the song language, and keep
**Extract lyrics automatically** selected. The worker downloads the audio with
yt-dlp, separates vocals, transcribes them with multilingual Whisper medium,
saves the extracted draft, and pauses for review. Edit the text and approve it
to align the words and render the video, or reject it to cancel the job. Empty or
wrong-script drafts stay available for correction; approval requires valid lyrics
in the selected song language. Malayalam/Hindi lyrics appear
in English letters, not an English translation. The text download retains the
original-language transcript. Automatic lyrics also work with uploaded files.

Node.js 22+ must be on the worker PATH for yt-dlp's YouTube JavaScript challenges;
the default Docker image includes Node and the ASR dependencies. The explicit web
checkbox enables transcription for that job; the legacy CLI opt-in flag applies
only to `karaoke transcribe`.

Downloads are limited by `KARAOKE_MAX_UPLOAD_SIZE_MB`,
`KARAOKE_MAX_AUDIO_DURATION_SECONDS`, and `KARAOKE_YOUTUBE_DOWNLOAD_TIMEOUT_SECONDS`
(default 300). CPU separation still uses `KARAOKE_CPU_DURATION_CAP_SECONDS`.
Only individual YouTube videos are supported; playlist context is discarded,
and live streams are rejected. YouTube may block downloads with rate limits or
sign-in checks. In that case the job reports the problem; upload the file or try
again later. No browser cookies are accessed automatically.

Transcription is a draft, especially for singing. Review and edit the displayed
words and timing after processing. Rerenders reuse verified downloads, audio
stems, transcripts, and alignment.

## Optional Hindi draft transcription

```bash
pip install -e '.[asr]'
KARAOKE_ENABLE_ASR_ASSIST=true karaoke transcribe hindi.mp3 -o hindi-draft.txt
```

The command uses the multilingual Whisper medium checkpoint on CPU. Review the
draft and save the corrected text before running the karaoke pipeline. Phase 10
supports Hindi drafts through this CLI command. The web workflow supports
automatic lyrics for Malayalam, Hindi, and English.

## Docker Compose

From the repository root:

```bash
docker compose -f docker/compose.yml up --build -d
docker compose -f docker/compose.yml logs -f api worker
```

Open `http://127.0.0.1:8080`. Compose binds the web service to loopback and keeps
Redis and the API on its private network. Named volumes retain jobs, model
weights, and the Redis queue. Use `KARAOKE_WEB_PORT` to select a different host
port. The default image builds CPU separation, alignment, and transcription dependencies.
Set `KARAOKE_EXTRAS=cpu` to omit transcription.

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
