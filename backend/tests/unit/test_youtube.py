from pathlib import Path

import pytest

from karaoke.config import Settings
from karaoke.errors import JobCancelledError, KaraokeUserError
from karaoke.stages.youtube import download_youtube, youtube_url

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "url",
    [
        "https://youtu.be/Rs2PIO7ZVxs?si=anything",
        "https://www.youtube.com/watch?v=Rs2PIO7ZVxs&list=ignore",
        "https://m.youtube.com/shorts/Rs2PIO7ZVxs",
        "https://youtube.com/embed/Rs2PIO7ZVxs",
    ],
)
def test_canonical_video_url(url: str) -> None:
    assert youtube_url(url) == "https://www.youtube.com/watch?v=Rs2PIO7ZVxs"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/private",
        "file:///tmp/a",
        "https://youtube.com.evil.test/watch?v=Rs2PIO7ZVxs",
        "https://youtube.com@127.0.0.1/watch?v=Rs2PIO7ZVxs",
        "https://youtube.com:8443/watch?v=Rs2PIO7ZVxs",
        "https://youtube.com/playlist?list=abc",
        "https://youtu.be/invalid",
        "--exec rm",
    ],
)
def test_rejects_non_video_urls(url: str) -> None:
    with pytest.raises(KaraokeUserError):
        youtube_url(url)


def test_download_bounds_and_atomic_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def tool(args, **kwargs):
        calls.append(args)
        if "--skip-download" in args:
            return b'{"duration": 15, "is_live": false}'
        output = Path(args[args.index("--output") + 1].replace("%(ext)s", "webm"))
        output.write_bytes(b"audio")
        kwargs["cancel_check"]()
        return b""

    monkeypatch.setattr("karaoke.stages.youtube.run_media_tool", tool)
    destination = tmp_path / "input.media"
    download_youtube("https://youtu.be/Rs2PIO7ZVxs", destination, Settings())
    assert destination.read_bytes() == b"audio"
    assert len(calls) == 2
    assert "--no-playlist" in calls[1]
    assert "--max-filesize" in calls[1]
    assert not list(tmp_path.glob(".youtube-*"))


@pytest.mark.parametrize(
    "metadata", [b'{"duration": 9999}', b'{"duration": 10, "is_live": true}', b"{}"]
)
def test_rejects_long_live_or_unknown_duration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, metadata: bytes
) -> None:
    calls = []

    def tool(args, **kwargs):
        calls.append(args)
        return metadata

    monkeypatch.setattr("karaoke.stages.youtube.run_media_tool", tool)
    with pytest.raises(KaraokeUserError):
        download_youtube("https://youtu.be/Rs2PIO7ZVxs", tmp_path / "input.media", Settings())
    assert len(calls) == 1
    assert not (tmp_path / "input.media").exists()


def test_download_cancellation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def cancelled():
        raise JobCancelledError()

    def tool(args, **kwargs):
        kwargs["cancel_check"]()

    monkeypatch.setattr("karaoke.stages.youtube.run_media_tool", tool)
    with pytest.raises(JobCancelledError):
        download_youtube(
            "https://youtu.be/Rs2PIO7ZVxs",
            tmp_path / "input.media",
            Settings(),
            cancel_check=cancelled,
        )


def test_bot_block_has_actionable_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def tool(args, **kwargs):
        raise ValueError("HTTP Error 429: Sign in to confirm you're not a bot")

    monkeypatch.setattr("karaoke.stages.youtube.run_media_tool", tool)
    with pytest.raises(KaraokeUserError, match="sign-in check"):
        download_youtube("https://youtu.be/Rs2PIO7ZVxs", tmp_path / "input.media", Settings())


def test_oversize_download_is_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def tool(args, **kwargs):
        if "--skip-download" in args:
            return b'{"duration": 15}'
        output = Path(args[args.index("--output") + 1].replace("%(ext)s", "webm"))
        output.write_bytes(b"x" * (1024 * 1024 + 1))
        kwargs["cancel_check"]()
        return b""

    monkeypatch.setattr("karaoke.stages.youtube.run_media_tool", tool)
    with pytest.raises(KaraokeUserError, match="size limit"):
        download_youtube(
            "https://youtu.be/Rs2PIO7ZVxs", tmp_path / "input.media", Settings(max_upload_size_mb=1)
        )
    assert not (tmp_path / "input.media").exists()
    assert not list(tmp_path.glob(".youtube-*"))
