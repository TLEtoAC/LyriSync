"""Align original-script lyric words with the isolated vocal track."""

from __future__ import annotations

import math
from pathlib import Path

from karaoke.config import Settings
from karaoke.domain.types import AlignedLine, AlignedWord, Language, LyricLine, LyricWord
from karaoke.errors import AlignmentError, LyricsError
from karaoke.models_registry import ensure_model
from karaoke.stages.media import wav_duration

Timing = tuple[float, float, float]
_MAX_TRELLIS_CELLS = 80_000_000


def _attach_timings(
    lines: list[LyricLine], timings: list[Timing], duration: float, settings: Settings
) -> list[AlignedLine]:
    if len(timings) != sum(len(line.words) for line in lines):
        raise AlignmentError("The aligner did not return a timing for every lyric word.")
    remaining = iter(timings)
    result = []
    previous_end = 0.0

    for line in lines:
        words: list[AlignedWord] = []
        for source in line.words:
            start, end, score = next(remaining)
            if not 0 <= previous_end <= start < end <= duration or not 0 <= score <= 1:
                raise AlignmentError(f"Invalid timing for lyric line {line.line_index + 1}.")
            gap = bool(words) and start - previous_end > settings.aligner_max_gap_seconds
            words.append(
                AlignedWord(
                    source.text,
                    start,
                    end,
                    score,
                    source.line_index,
                    source.word_index,
                    is_flagged=gap or score < settings.aligner_low_score_threshold,
                )
            )
            previous_end = end
        result.append(AlignedLine(line.text, line.line_index, words, line.is_blank))
    return result


def _model_timings(
    vocals: Path, words: list[LyricWord], language: Language, duration: float, settings: Settings
) -> list[Timing]:
    try:
        import torch
        from ctc_forced_aligner import (
            generate_emissions,
            get_alignments,
            get_spans,
            load_alignment_model,
            load_audio,
            preprocess_text,
        )
    except ImportError as exc:
        raise AlignmentError("Install the Karaoke Forge alignment extra to use MMS.") from exc

    device = settings.aligner_device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"

    original = [word.text for word in words]
    try:
        tokens, source = preprocess_text(
            " ".join(original), romanize=True, language=language.to_iso639_3()
        )
        if source[1::2] != original or len(tokens) != 2 * len(original):
            raise AlignmentError("Aligner preprocessing changed the source word boundaries.")
        for word, token in zip(words, tokens[1::2], strict=True):
            if not token:
                raise LyricsError(
                    f"Could not align '{word.text}' on line {word.line_index + 1}.",
                    hint="Spell out numbers and use words in the selected script or Latin.",
                )
        label_count = sum(len(token.split()) for token in tokens)
        if math.ceil(duration * 50) * label_count > _MAX_TRELLIS_CELLS:
            raise AlignmentError(
                "The audio and lyrics are too long to align together. Use a shorter clip."
            )

        model_path = ensure_model("mms-aligner", settings=settings)
        model, tokenizer = load_alignment_model(device, model_path=str(model_path))
        vocabulary = {token.lower() for token in tokenizer.get_vocab()} | {"<star>"}
        if any(label not in vocabulary for token in tokens for label in token.split()):
            raise AlignmentError("The chosen lyrics contain sounds outside the aligner vocabulary.")
        waveform = load_audio(str(vocals), model.dtype, model.device)
        emissions, stride = generate_emissions(model, waveform, batch_size=1)
        labels = " ".join(tokens).split()
        repeats = sum(left == right for left, right in zip(labels, labels[1:], strict=False))
        if len(labels) + repeats > len(emissions):
            raise LyricsError("The vocal track is too short for the supplied lyrics.")
        segments, scores, blank = get_alignments(emissions, tokens, tokenizer)
        spans = get_spans(tokens, segments, blank)
        if len(spans) != len(tokens):
            raise AlignmentError("The aligner lost token spans while matching the lyrics.")

        timings = []
        for span in spans[1::2]:
            first = next(segment.start for segment in span if segment.label != blank)
            stop = 1 + next(segment.end for segment in reversed(span) if segment.label != blank)
            score = math.exp(float(scores[first:stop].mean()))
            timings.append((first * stride / 1000, min(stop * stride / 1000, duration), score))
        return timings
    except (AssertionError, KeyError, RuntimeError, StopIteration, ValueError, OSError) as exc:
        raise AlignmentError(f"MMS alignment failed: {exc}") from exc


def align_lyrics(
    vocals: Path, lines: list[LyricLine], language: Language, settings: Settings
) -> list[AlignedLine]:
    duration = wav_duration(vocals)
    words = [word for line in lines for word in line.words]
    if not words:
        raise LyricsError("Lyrics must contain at least one word.")
    if settings.fast_fake_mode:
        step = duration / len(words)
        timings = [
            (index * step, min((index + 0.8) * step, duration), 0.0) for index in range(len(words))
        ]
    else:
        timings = _model_timings(vocals, words, language, duration, settings)
    return _attach_timings(lines, timings, duration, settings)
