"""
tests/unit/test_config.py
--------------------------
Unit tests for karaoke/config.py.

Tests:
  - Default values load without errors.
  - Environment variable overrides are picked up.
  - Validator rejects invalid device strings.
  - Validator rejects out-of-range volume and threshold values.
  - get_settings() returns the same instance (cached singleton).
  - resolve_path() returns an absolute path relative to a base.

Marked: unit (fast, no I/O, no model loading).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from karaoke.config import Settings, get_settings, resolve_path


@pytest.mark.unit
class TestSettingsDefaults:
    """Verify that default values are sane and type-correct."""

    def test_jobs_dir_default(self) -> None:
        s = Settings()
        assert s.jobs_dir == Path("jobs")

    def test_separator_model_default(self) -> None:
        s = Settings()
        assert s.separator_model == "htdemucs_ft"

    def test_separator_device_default(self) -> None:
        s = Settings()
        assert s.separator_device == "auto"

    def test_guide_vocal_volume_default(self) -> None:
        s = Settings()
        assert s.guide_vocal_volume == 0.0

    def test_aligner_threshold_default(self) -> None:
        s = Settings()
        assert 0.0 < s.aligner_low_score_threshold <= 1.0

    def test_max_upload_size_positive(self) -> None:
        s = Settings()
        assert s.max_upload_size_mb > 0

    def test_fast_fake_mode_off_by_default(self) -> None:
        s = Settings()
        assert s.fast_fake_mode is False

    def test_enable_asr_assist_off_by_default(self) -> None:
        s = Settings()
        assert s.enable_asr_assist is False


@pytest.mark.unit
class TestSettingsEnvOverride:
    """Verify that KARAOKE_* env vars override defaults."""

    def test_jobs_dir_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("KARAOKE_JOBS_DIR", "/tmp/test-jobs")
        get_settings.cache_clear()
        try:
            s = Settings()
            assert s.jobs_dir == Path("/tmp/test-jobs")
        finally:
            get_settings.cache_clear()

    def test_max_upload_size_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("KARAOKE_MAX_UPLOAD_SIZE_MB", "250")
        s = Settings()
        assert s.max_upload_size_mb == 250

    def test_fast_fake_mode_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("KARAOKE_FAST_FAKE_MODE", "true")
        s = Settings()
        assert s.fast_fake_mode is True

    def test_redis_url_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("KARAOKE_REDIS_URL", "redis://myhost:6380/1")
        s = Settings()
        assert s.redis_url == "redis://myhost:6380/1"


@pytest.mark.unit
class TestSettingsValidation:
    """Verify that validators reject invalid values."""

    def test_invalid_device_raises(self) -> None:
        with pytest.raises(ValidationError):
            Settings(separator_device="tpu")  # type: ignore[arg-type]

    def test_cuda_n_device_accepted(self) -> None:
        # cuda:0, cuda:1, etc. are valid device specifiers.
        s = Settings(separator_device="cuda:0")
        assert s.separator_device == "cuda:0"

    def test_volume_above_1_raises(self) -> None:
        with pytest.raises(ValidationError):
            Settings(guide_vocal_volume=1.5)  # type: ignore[arg-type]

    def test_volume_below_0_raises(self) -> None:
        with pytest.raises(ValidationError):
            Settings(guide_vocal_volume=-0.1)  # type: ignore[arg-type]

    def test_threshold_above_1_raises(self) -> None:
        with pytest.raises(ValidationError):
            Settings(aligner_low_score_threshold=1.1)  # type: ignore[arg-type]


@pytest.mark.unit
class TestGetSettingsSingleton:
    """Verify that get_settings() returns the cached singleton."""

    def test_same_instance(self) -> None:
        get_settings.cache_clear()
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2

    def test_cache_clear_produces_new_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        get_settings.cache_clear()
        s1 = get_settings()
        get_settings.cache_clear()
        monkeypatch.setenv("KARAOKE_MAX_UPLOAD_SIZE_MB", "111")
        s2 = get_settings()
        assert s1 is not s2
        assert s2.max_upload_size_mb == 111
        get_settings.cache_clear()


@pytest.mark.unit
class TestResolvePath:
    """Verify resolve_path() returns absolute paths correctly."""

    def test_relative_path_resolved(self, tmp_path: Path) -> None:
        result = resolve_path(Path("jobs"), base=tmp_path)
        assert result.is_absolute()
        assert result == (tmp_path / "jobs").resolve()

    def test_already_absolute_path(self, tmp_path: Path) -> None:
        abs_path = tmp_path / "data"
        result = resolve_path(abs_path, base=tmp_path)
        assert result == abs_path.resolve()
