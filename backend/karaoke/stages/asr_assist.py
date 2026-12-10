"""Optional Hindi draft transcription for review before forced alignment."""

from __future__ import annotations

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
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise KaraokeUserError(
            "Install the Karaoke Forge asr extra to use Hindi draft transcription.",
            stage=Stage.ASR_ASSIST,
        ) from exc

    with TemporaryDirectory(prefix="karaoke-asr-") as directory:
        normalized = Path(directory) / "audio.wav"
        extract_audio(media, normalized, settings)
        checkpoint = ensure_model("faster-whisper-medium", settings=settings)
        try:
            model = WhisperModel(str(checkpoint), device="cpu", compute_type="int8", cpu_threads=4)
            segments, _info = model.transcribe(
                str(normalized),
                language="hi",
                task="transcribe",
                vad_filter=True,
                condition_on_previous_text=False,
            )
            lines = []
            for segment in segments:
                line = " ".join(segment.text.split())
                if line:
                    lines.append(line)
        except (OSError, RuntimeError, ValueError) as exc:
            raise KaraokeInternalError(
                f"Hindi draft transcription failed: {exc}", stage=Stage.ASR_ASSIST
            ) from exc

    if not lines:
        raise LyricsError("No Hindi speech was detected in the input audio.")
    draft = "\n".join(lines) + "\n"
    parse_lyrics(draft, Language.HINDI)
    return draft
