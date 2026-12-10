"""
tests/unit/test_cli.py
-----------------------
Unit tests for karaoke/cli.py.

Tests:
  - `karaoke --help` exits 0 and contains expected subcommand names.
  - `karaoke version` prints the version string.
  - `karaoke licenses` prints a table (no crash).
  - `karaoke media` rejects missing input.
  - `karaoke run` protects existing output files.
  - `karaoke check` exits 0 when jobs_dir is writable.

Marked: unit.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from karaoke import __version__
from karaoke.cli import app

runner = CliRunner()


@pytest.mark.unit
class TestCliHelp:
    def test_help_exits_zero(self) -> None:
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0

    def test_help_mentions_run(self) -> None:
        result = runner.invoke(app, ["--help"])
        assert "run" in result.output

    def test_help_mentions_licenses(self) -> None:
        result = runner.invoke(app, ["--help"])
        assert "licenses" in result.output

    def test_help_mentions_check(self) -> None:
        result = runner.invoke(app, ["--help"])
        assert "check" in result.output


@pytest.mark.unit
class TestCliVersion:
    def test_version_output(self) -> None:
        result = runner.invoke(app, ["version"])
        assert result.exit_code == 0
        assert __version__ in result.output


@pytest.mark.unit
class TestCliLicenses:
    def test_licenses_exits_zero(self) -> None:
        result = runner.invoke(app, ["licenses"])
        assert result.exit_code == 0

    def test_licenses_mentions_mms(self) -> None:
        result = runner.invoke(app, ["licenses"])
        # The licence table should mention CC-BY-NC or the model display name.
        assert "CC-BY-NC" in result.output or "MMS" in result.output


@pytest.mark.unit
class TestCliInvalidInputs:
    """Invalid inputs produce actionable errors."""

    def test_media_rejects_missing_file(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["media", str(tmp_path / "missing.mp3")])

        assert result.exit_code == 1
        assert "Could not open" in result.output

    def test_run_rejects_an_existing_output(self, tmp_path: Path) -> None:
        output = tmp_path / "song.mp4"
        output.write_text("original")
        result = runner.invoke(
            app, ["run", "song.mp3", "lyrics.txt", "--lang", "ml", "-o", str(output)]
        )
        assert result.exit_code == 1
        assert "already exists" in result.output
        assert output.read_text() == "original"


@pytest.mark.unit
class TestCliCheck:
    def test_check_exits_zero_when_writable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("KARAOKE_JOBS_DIR", str(tmp_path / "jobs"))
        monkeypatch.setenv("KARAOKE_FAST_FAKE_MODE", "true")
        monkeypatch.setattr("karaoke.cli.check_render_environment", lambda settings: [])
        from karaoke.config import get_settings

        get_settings.cache_clear()
        try:
            result = runner.invoke(app, ["check"])
            assert result.exit_code == 0
        finally:
            get_settings.cache_clear()
