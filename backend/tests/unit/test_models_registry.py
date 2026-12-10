"""
tests/unit/test_models_registry.py
------------------------------------
Unit tests for karaoke/models_registry.py.

Tests:
  - _REGISTRY contains the expected model names.
  - get_model_info() returns a ModelInfo for known names.
  - get_model_info() raises KeyError for unknown names.
  - list_models() returns all registered models.
  - write_license_manifest() writes valid JSON with expected keys.
  - mms-aligner is flagged is_commercial_ok=False.
  - htdemucs_ft is flagged is_commercial_ok=True.

Marked: unit.
"""

from __future__ import annotations

import json

import pytest

from karaoke.models_registry import get_model_info, list_models, write_license_manifest


@pytest.mark.unit
class TestRegistry:
    def test_known_models_present(self) -> None:
        models = {m.name for m in list_models()}
        assert "htdemucs_ft" in models
        assert "mms-aligner" in models
        assert "faster-whisper-medium" in models

    def test_get_model_info_known(self) -> None:
        info = get_model_info("htdemucs_ft")
        assert info.name == "htdemucs_ft"
        assert info.stage == "separation"

    def test_get_model_info_unknown_raises(self) -> None:
        with pytest.raises(KeyError):
            get_model_info("nonexistent-model-xyz")

    def test_mms_aligner_non_commercial(self) -> None:
        info = get_model_info("mms-aligner")
        assert info.is_commercial_ok is False
        assert "CC-BY-NC" in info.license_spdx

    def test_htdemucs_ft_weights_are_restricted(self) -> None:
        info = get_model_info("htdemucs_ft")
        assert info.is_commercial_ok is False
        assert info.license_spdx == "LicenseRef-Demucs-Scientific-Use"

    def test_all_models_have_license_url(self) -> None:
        for m in list_models():
            assert m.license_url.startswith("http"), (
                f"Model '{m.name}' has an invalid license_url: '{m.license_url}'"
            )


@pytest.mark.unit
class TestLicenseManifest:
    def test_write_manifest_valid_json(self, tmp_path: pytest.TempPathFactory) -> None:
        output = tmp_path / "manifest.json"
        write_license_manifest(output)
        data = json.loads(output.read_text())
        assert isinstance(data, list)
        assert len(data) > 0

    def test_manifest_has_expected_keys(self, tmp_path: pytest.TempPathFactory) -> None:
        output = tmp_path / "manifest.json"
        write_license_manifest(output)
        data = json.loads(output.read_text())
        required_keys = {
            "name",
            "display_name",
            "stage",
            "license_spdx",
            "license_url",
            "is_commercial_ok",
        }
        for entry in data:
            assert required_keys.issubset(entry.keys()), (
                f"Entry for '{entry.get('name')}' is missing keys: {required_keys - entry.keys()}"
            )
