"""Multilingual lyric transcription and the legacy opt-in Hindi CLI helper."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from karaoke.config import Settings
from karaoke.domain.types import Language
from karaoke.errors import KaraokeInternalError, KaraokeUserError, LyricsError, Stage
from karaoke.models_registry import ensure_model
from karaoke.stages.lyrics import parse_lyrics
from karaoke.stages.media import extract_audio


def transcribe_hindi(media: Path, language: Language, settings: Settings) -> str:
    if language is not Language.HINDI:
        raise KaraokeUserError(
            "Draft transcription is available for Hindi.", stage=Stage.ASR_ASSIST
        )
    if not settings.enable_asr_assist:
        raise KaraokeUserError(
            "Hindi draft transcription is disabled.",
            stage=Stage.ASR_ASSIST,
            hint="Set KARAOKE_ENABLE_ASR_ASSIST=true and install the backend with the asr extra.",
        )
    with TemporaryDirectory(prefix="karaoke-asr-") as directory:
        normalized = Path(directory) / "audio.wav"
        extract_audio(media, normalized, settings)
        return transcribe_vocals(normalized, language, settings)


def transcribe_vocals(
    vocals: Path,
    language: Language,
    settings: Settings,
    *,
    cancel_check: Callable[[], None] | None = None,
) -> str:
    """Transcribe isolated singing in its source language, before romanization."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise KaraokeUserError(
            "Automatic lyrics need the asr extra: pip install -e '.[asr]'.",
            stage=Stage.ASR_ASSIST,
        ) from exc
    if cancel_check:
        cancel_check()
    checkpoint = ensure_model("faster-whisper-medium", settings=settings)
    try:
        model = WhisperModel(str(checkpoint), device="cpu", compute_type="int8", cpu_threads=4)
        segments, _info = model.transcribe(
            str(vocals),
            language=language.value,
            task="transcribe",
            vad_filter=False,
            condition_on_previous_text=False,
            beam_size=5,
        )
        lines = []
        for segment in segments:
            if cancel_check:
                cancel_check()
            line = " ".join(segment.text.split())
            if line:
                lines.append(line)
    except (OSError, RuntimeError, ValueError) as exc:
        raise KaraokeInternalError(
            "Automatic lyrics could not be extracted. Try supplying the lyrics manually.",
            stage=Stage.ASR_ASSIST,
        ) from exc
    if not lines:
        raise LyricsError("No lyrics were detected. Try supplying the lyrics manually.")
    draft = "\n".join(lines) + "\n"
    parse_lyrics(draft, language)
    return draft
