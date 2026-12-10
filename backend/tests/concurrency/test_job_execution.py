import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import monotonic

import pytest

from karaoke.config import Settings
from karaoke.domain.types import Language
from karaoke.errors import JobCancelledError, KaraokeUserError
from karaoke.pipeline import run_pipeline
from karaoke.stages.media import run_media_tool

pytestmark = pytest.mark.concurrency


def test_two_runners_cannot_write_the_same_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, finish = Event(), Event()
    destination = tmp_path / "song_karaoke.mp4"

    def controlled_stage(*args: object) -> Path:
        entered.set()
        if not finish.wait(3):
            raise RuntimeError("Concurrent runner did not finish.")
        destination.write_bytes(b"result")
        return destination

    monkeypatch.setattr("karaoke.pipeline._run_stages", controlled_stage)
    paths = (tmp_path, tmp_path / "audio.wav", tmp_path / "lyrics.txt", Language.HINDI)
    settings = Settings()
    with ThreadPoolExecutor(max_workers=1) as executor:
        first = executor.submit(run_pipeline, *paths, settings=settings)
        try:
            assert entered.wait(2)
            with pytest.raises(KaraokeUserError, match="already running"):
                run_pipeline(*paths, settings=settings)
        finally:
            finish.set()
        assert first.result(timeout=3) == destination


@pytest.mark.skipif(os.name != "posix", reason="PID liveness probe requires POSIX")
def test_cancel_reaps_active_subprocess(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    program = "import os, pathlib, sys, time; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(20)"

    def cancel() -> None:
        if pid_file.exists():
            raise JobCancelledError()

    start = monotonic()
    with pytest.raises(JobCancelledError):
        run_media_tool(
            [sys.executable, "-c", program, str(pid_file)], timeout=10, cancel_check=cancel
        )
    assert monotonic() - start < 5
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
