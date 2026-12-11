from pathlib import Path

import pytest

from karaoke.config import Settings
from karaoke.domain.types import Language
from karaoke.errors import KaraokeUserError
from karaoke.stages.asr_assist import transcribe_hindi

pytestmark = pytest.mark.unit


def test_asr_is_opt_in(tmp_path: Path) -> None:
    with pytest.raises(KaraokeUserError, match="disabled"):
        transcribe_hindi(tmp_path / "unused.wav", Language.HINDI, Settings(enable_asr_assist=False))


def test_asr_rejects_malayalam(tmp_path: Path) -> None:
    with pytest.raises(KaraokeUserError, match="available for Hindi"):
        transcribe_hindi(
            tmp_path / "unused.wav", Language.MALAYALAM, Settings(enable_asr_assist=True)
        )


@pytest.mark.parametrize(
    "language, text",
    [(Language.HINDI, "आज गीत"), (Language.MALAYALAM, "ദേവി"), (Language.ENGLISH, "Hello world")],
)
def test_transcribes_vocals_in_source_language(tmp_path, monkeypatch, language, text):
    import sys
    from types import SimpleNamespace

    from karaoke.stages.asr_assist import transcribe_vocals
    from karaoke.stages.transliteration import romanize_word

    calls = []

    class Model:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, source, **kwargs):
            calls.append(kwargs)
            return iter([SimpleNamespace(text=text)]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=Model))
    monkeypatch.setattr("karaoke.stages.asr_assist.ensure_model", lambda *args, **kwargs: tmp_path)
    draft = transcribe_vocals(tmp_path / "vocals.wav", language, Settings())
    assert draft == text + "\n"
    assert calls[0]["language"] == language.value
    assert calls[0]["task"] == "transcribe"
    if language == Language.ENGLISH:
        assert romanize_word(text, language) == text
        assert language.to_iso639_3() == "eng"
