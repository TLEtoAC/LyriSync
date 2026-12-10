# Karaoke Forge system flow

The CLI and Redis worker call the same seven-stage pipeline.

| Stage | Input | Published artifact |
|---|---|---|
| Lyrics | Original-script UTF-8 text and language | `lyrics.json` with stable line and word IDs |
| Media | First audio stream of a local audio/video file | `audio.wav` at 44.1 kHz, stereo PCM |
| Separation | Normalized mix | `vocals.wav` and `instrumental.wav` |
| Alignment | Vocal stem and parsed lyrics | `alignment.json` with word times and flags |
| Romanization | Alignment and optional edits | `romanization.json` with display text and timings |
| Subtitles | Timed display words and style | `karaoke.ass` with libass word highlighting |
| Render | Instrumental, optional guide vocal, and ASS | `song_karaoke.mp4` |

The pipeline validates lyric input before loading models. Original-script words
remain the alignment source. Display spelling changes preserve the alignment
and source word IDs. Blank lyric lines retain their indices.

## Job lifecycle

The API stores each upload under a generated UUID and enqueues it in Redis.
An RQ worker reads the persisted request, acquires the job's execution lock,
and publishes progress snapshots to `state.json`. The API exposes the same
snapshots through polling and server-sent events.

A pending or running job transitions to done, failed, or cancelled. The cancel
endpoint writes an independent marker. FFmpeg subprocesses stop when the marker
is observed. In-process model stages check it at stage boundaries. A failed job
retains its verified artifacts and stores its failing stage and error.

## Resume and rerender

Each stage records an input and settings fingerprint plus the output digests
after publishing the complete artifact set. A restarted job checks the record
and the files before reusing work. Audio, lyrics, and display edits invalidate only
the dependent stages. A fast test run and a real model run use different
separation and alignment fingerprints. A per-job execution lock prevents
concurrent writers.
