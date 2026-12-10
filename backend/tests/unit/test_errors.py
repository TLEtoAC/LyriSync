"""
tests/unit/test_errors.py
--------------------------
Unit tests for karaoke/errors.py.

Tests:
  - Error hierarchy (isinstance checks).
  - to_dict() contains expected keys and values.
  - Stage-specific subclasses set the correct stage.
  - JobCancelledError is not a user error (not KaraokeUserError).
  - FontCheckError and ModelDownloadError have useful messages.

Marked: unit (fast, no I/O, no model loading).
"""

from __future__ import annotations

import pytest

from karaoke.errors import (
    AlignmentError,
    FontCheckError,
    JobCancelledError,
    JobNotFoundError,
    KaraogeError,
    KaraokeInternalError,
    KaraokeUserError,
    LyricsError,
    MediaError,
    ModelDownloadError,
    RenderError,
    SeparationError,
    Stage,
    SubtitleError,
    TransliterationError,
)


@pytest.mark.unit
class TestErrorHierarchy:
    """Verify the two-tier hierarchy: user errors vs internal errors."""

    def test_media_error_is_user_error(self) -> None:
        err = MediaError("bad file")
        assert isinstance(err, KaraokeUserError)
        assert isinstance(err, KaraogeError)

    def test_separation_error_is_internal(self) -> None:
        err = SeparationError("demucs failed")
        assert isinstance(err, KaraokeInternalError)
        assert not isinstance(err, KaraokeUserError)

    def test_lyrics_error_is_user_error(self) -> None:
        err = LyricsError("empty lyrics")
        assert isinstance(err, KaraokeUserError)

    def test_alignment_error_is_internal(self) -> None:
        err = AlignmentError("0 words returned")
        assert isinstance(err, KaraokeInternalError)

    def test_transliteration_error_is_internal(self) -> None:
        assert isinstance(TransliterationError("x"), KaraokeInternalError)

    def test_subtitle_error_is_internal(self) -> None:
        assert isinstance(SubtitleError("x"), KaraokeInternalError)

    def test_render_error_is_internal(self) -> None:
        assert isinstance(RenderError("x"), KaraokeInternalError)

    def test_job_cancelled_is_base_only(self) -> None:
        err = JobCancelledError()
        assert isinstance(err, KaraogeError)
        assert not isinstance(err, KaraokeUserError)
        assert not isinstance(err, KaraokeInternalError)

    def test_job_not_found_is_user_error(self) -> None:
        err = JobNotFoundError("abc-123")
        assert isinstance(err, KaraokeUserError)
        assert err.job_id == "abc-123"


@pytest.mark.unit
class TestStageAssignment:
    """Verify that stage-specific errors carry the correct Stage enum value."""

    def test_media_stage(self) -> None:
        assert MediaError("x").stage == Stage.MEDIA

    def test_separation_stage(self) -> None:
        assert SeparationError("x").stage == Stage.SEPARATION

    def test_lyrics_stage(self) -> None:
        assert LyricsError("x").stage == Stage.LYRICS

    def test_alignment_stage(self) -> None:
        assert AlignmentError("x").stage == Stage.ALIGNMENT

    def test_transliteration_stage(self) -> None:
        assert TransliterationError("x").stage == Stage.TRANSLITERATION

    def test_subtitle_stage(self) -> None:
        assert SubtitleError("x").stage == Stage.SUBTITLES

    def test_render_stage(self) -> None:
        assert RenderError("x").stage == Stage.RENDER


@pytest.mark.unit
class TestToDict:
    """Verify that to_dict() produces the expected structure for the API layer."""

    def test_base_to_dict_keys(self) -> None:
        err = MediaError("bad file", hint="Try a different format.")
        d = err.to_dict()
        assert "error_type" in d
        assert "message" in d
        assert "stage" in d
        assert "hint" in d

    def test_error_type_is_class_name(self) -> None:
        err = AlignmentError("0 words")
        assert err.to_dict()["error_type"] == "AlignmentError"

    def test_stage_serialized_as_string(self) -> None:
        err = MediaError("bad")
        d = err.to_dict()
        assert d["stage"] == "media"  # Stage.MEDIA.value

    def test_hint_included_for_user_errors(self) -> None:
        err = LyricsError("empty", hint="Paste your lyrics in Malayalam script.")
        assert err.to_dict()["hint"] == "Paste your lyrics in Malayalam script."

    def test_no_stage_when_none(self) -> None:
        err = KaraokeUserError("generic error")
        assert err.to_dict()["stage"] is None


@pytest.mark.unit
class TestFontCheckError:
    """FontCheckError should carry font_name and fonts_dir attributes."""

    def test_attributes(self) -> None:
        err = FontCheckError(font_name="Noto Sans", fonts_dir="/app/fonts")
        assert err.font_name == "Noto Sans"
        assert err.fonts_dir == "/app/fonts"
        assert "Noto Sans" in str(err)
        assert "/app/fonts" in str(err)

    def test_is_internal_error(self) -> None:
        err = FontCheckError("Noto Sans", "/app/fonts")
        assert isinstance(err, KaraokeInternalError)


@pytest.mark.unit
class TestModelDownloadError:
    """ModelDownloadError should include model name and reason."""

    def test_message_contains_model_name(self) -> None:
        err = ModelDownloadError("mms-aligner", "timeout after 30s")
        assert "mms-aligner" in str(err)
        assert "timeout after 30s" in str(err)

    def test_is_internal_error(self) -> None:
        assert isinstance(ModelDownloadError("x", "y"), KaraokeInternalError)
