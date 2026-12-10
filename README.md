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

```bash
# Phase 7+ — not yet implemented; see CHANGELOG.md for current status
git clone <repo> karaoke-forge
cd karaoke-forge/backend
pip install -e ".[cpu,dev]"
karaoke --help
karaoke check          # startup self-check
karaoke media song.mp3 # validates and writes a normalized WAV in the job directory
# karaoke run song.mp3 lyrics.txt --lang ml -o out.mp4   (Phase 7)
```

---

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
| 7 | Render + CLI milestone | 🔲 Pending |
| 8 | Job queue + API | 🔲 Pending |
| 9 | React frontend | 🔲 Pending |
| 10 | Hindi ASR assist | 🔲 Pending |
| 11 | Docker packaging + benchmark | 🔲 Pending |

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
