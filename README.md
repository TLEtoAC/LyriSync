# Karaoke Forge

> Generate karaoke videos with **word-by-word highlighting** for **Malayalam** and **Hindi** songs.
> Lyrics displayed in **romanized English letters**, synced to the original Indic script.

---

## How it works

1. **Upload** your song (MP3/MP4) and paste the lyrics in the original script (Malayalam/Devanagari).
2. The pipeline **separates vocals** from the instrumental (Demucs).
3. **Forced alignment** maps each original-script word to a precise timestamp (ctc-forced-aligner).
4. Words are **transliterated** to romanized English and shown with a sweeping karaoke highlight.
5. **Download** an MP4 with the instrumental audio and karaoke subtitles.

---

## Quick start (CLI)

Use Python 3.11 or 3.12, FFmpeg with libass, fontconfig, and a Noto Sans TTF in
`backend/fonts/`. On macOS, use `brew install ffmpeg-full fontconfig` and put the
keg on PATH with `export PATH="$(brew --prefix ffmpeg-full)/bin:$PATH"`. On Debian
or Ubuntu, install `ffmpeg`, `fontconfig`, and `fonts-noto-core`; you can set
`KARAOKE_FONTS_DIR=/usr/share/fonts/truetype/noto`.

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e '.[cpu]'
karaoke check
karaoke run song.mp3 lyrics.txt --lang ml -o out.mp4
```

Use `--lang hi` for Hindi. The first run downloads the models. To retry, repeat
the command with `--resume JOB_ID` using the ID printed by the CLI. Use
`--overwrite` to replace an existing output or pick a different destination.

`karaoke media song.mp3` only validates and normalizes the first audio track.

---

## Run the web interface locally

Run Redis on the configured address, then start `karaoke serve --host 127.0.0.1`
and `karaoke worker` in separate terminals with the backend environment activated.
From `frontend/`, run `npm ci` and `npm run dev`. Open the URL printed by Vite.
The UI accepts audio or video and pasted or uploaded UTF-8 lyrics. It streams job
progress and offers separate vocal and instrumental WAV previews and downloads,
original lyrics as TXT, ASS subtitles, and the karaoke MP4. Expand the lyrics
editor to adjust spelling or timing and rerender. Lyrics must currently be supplied
in Malayalam or Hindi; automatic transcription remains an optional CLI feature.

## Run with Docker

```bash
docker compose -f docker/compose.yml up --build -d
```

Open `http://127.0.0.1:8080`. See [setup and operation](DOCUMENTATION.md) for
model storage, the API, and a lightweight development build.

## Optional Hindi draft

Install with `pip install -e '.[asr]'`, then run
`KARAOKE_ENABLE_ASR_ASSIST=true karaoke transcribe hindi.mp3 -o draft.txt`.
Review the draft before using it as karaoke lyrics.

## Project status

| Phase | Description | Status |
|-------|-------------|--------|
| 0 | Scaffold, tooling, documentation | ✅ Complete |
| 1 | Media stage + job store | ✅ Complete |
| 2 | Vocal separation (Demucs) | ✅ Complete |
| 3 | Lyrics model + script utilities | ✅ Complete |
| 4 | CTC forced alignment | ✅ Complete |
| 5 | Transliteration (romanization) | ✅ Complete |
| 6 | ASS subtitle generation | ✅ Complete |
| 7 | Render + CLI milestone | ✅ Complete |
| 8 | Job queue + API | ✅ Complete |
| 9 | React frontend | ✅ Complete |
| 10 | Hindi ASR assist | ✅ Complete |
| 11 | Docker packaging + benchmark | ✅ Complete |

---

## Legal notice

**You are responsible for having the rights to process any song or lyrics you upload.**
Karaoke Forge processes files locally on your machine. This repository ships no songs,
lyrics, or model weights.

The MMS forced aligner weights are licensed **CC-BY-NC-4.0 (non-commercial use only)**.
See [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) for all model licence information.

---

## Contributing

See [DOCUMENTATION.md](DOCUMENTATION.md) for setup instructions.
See [FLOW.md](FLOW.md) for the architecture and pipeline description.
See [LEARN.md](LEARN.md) if you are coming from a Java/Spring background.
See [DECISIONS.md](DECISIONS.md) for architecture decision records.
