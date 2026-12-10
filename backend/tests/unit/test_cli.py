"""
tests/unit/test_cli.py
-----------------------
Unit tests for karaoke/cli.py.

Tests:
  - `karaoke --help` exits 0 and contains expected subcommand names.
  - `karaoke version` prints the version string.
  - `karaoke licenses` prints a table (no crash).
  - `karaoke media` exits 2 with a Phase-not-implemented message (stub).
  - `karaoke run` exits 2 with a Phase-not-implemented message (stub).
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
class TestCliStubs:
    """Stub commands should exit with code 2 and a helpful message."""

    def test_media_stub_exits_2(self, tmp_path: Path) -> None:
        fake_audio = tmp_path / "song.mp3"
        fake_audio.touch()
        result = runner.invoke(app, ["media", str(fake_audio)])
        assert result.exit_code == 2
        assert "Phase 1" in result.output

    def test_run_stub_exits_2(self, tmp_path: Path) -> None:
        fake_audio = tmp_path / "song.mp3"
        fake_lyrics = tmp_path / "lyrics.txt"
        fake_audio.touch()
        fake_lyrics.touch()
        result = runner.invoke(app, ["run", str(fake_audio), str(fake_lyrics), "--lang", "ml"])
        assert result.exit_code == 2
        assert "Phase 7" in result.output


@pytest.mark.unit
class TestCliCheck:
    def test_check_exits_zero_when_writable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("KARAOKE_JOBS_DIR", str(tmp_path / "jobs"))
        from karaoke.config import get_settings

        get_settings.cache_clear()
        try:
            result = runner.invoke(app, ["check"])
            assert result.exit_code == 0
        finally:
            get_settings.cache_clear()
