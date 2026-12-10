# Benchmark Karaoke Forge

Activate the backend environment and set its font and model paths before running
the benchmark. Use media and lyrics you have permission to process.

```bash
cd backend
python ../benchmark/run.py track.wav lyrics.txt --lang hi --report /tmp/first-run.json
python ../benchmark/run.py track.wav lyrics.txt --lang hi --resume JOB_ID --report /tmp/resumed.json
```

Each report records elapsed and per-stage wall times, processing time divided by
audio duration, artifact size, model versions, and the number of flagged words.
For inference measurements, start with downloaded weights and create a new job.
Run each trial separately when comparing models or hardware.

To measure alignment quality, pass `--reference annotated.json`. Use the original
lyric indices, counting blank lines, and mark each word's start and end in seconds.

```json
[
  {"line_index": 0, "word_index": 0, "start": 0.21, "end": 0.73}
]
```

With references, the report includes matched-word counts and median and
90th-percentile absolute onset and end errors in milliseconds. Use independently
annotated sung recordings for singing-quality measurements. Synthetic speech
validates the integration and is suitable for repeatable timing measurements.


## Example smoke measurements

Apple M4, Python 3.11, CPU inference, four OpenMP threads, cached weights,
`htdemucs_ft`, and 640×360 output. The clips contain synthesized speech over
a generated tone. These runs verified the pipeline and measured one execution
per case.

| Case | Clip length | Wall time | Words flagged |
|---|---:|---:|---:|
| Hindi, new job | 2.58 s | 19.67 s | 0/7 |
| Hindi, resume | 2.58 s | 0.06 s | 0/7 |
| Malayalam, new job | 3.30 s | 9.58 s | 6/6 |
