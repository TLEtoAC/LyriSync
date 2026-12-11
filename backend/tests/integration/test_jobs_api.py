"""Exercise the HTTP lifecycle against a real Redis server and spawned worker."""

import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError
from rq import Queue, SpawnWorker
from rq.serializers import JSONSerializer

from karaoke.api.app import create_app
from karaoke.config import get_settings
from karaoke.jobs.queue import redis_connection
from tests.integration.test_pipeline import _font

pytestmark = pytest.mark.integration


@pytest.fixture
def redis_url() -> Iterator[str]:
    if shutil.which("redis-server") is None:
        pytest.skip("Redis is required")
    with TemporaryDirectory(prefix="kf-redis-", dir="/tmp") as tmp:
        socket = Path(tmp) / "redis.sock"
        with subprocess.Popen(
            [
                "redis-server",
                "--port",
                "0",
                "--unixsocket",
                str(socket),
                "--save",
                "",
                "--appendonly",
                "no",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as server:
            try:
                deadline = time.monotonic() + 5
                while not socket.exists() and time.monotonic() < deadline and server.poll() is None:
                    time.sleep(0.02)
                assert socket.exists()
                yield f"unix://{socket}"
            finally:
                server.terminate()


def _drain_worker() -> None:
    with redis_connection() as connection:
        queue = Queue(
            get_settings().rq_queue_name, connection=connection, serializer=JSONSerializer
        )
        SpawnWorker([queue], connection=connection, serializer=JSONSerializer).work(burst=True)


def test_submit_worker_stream_edit_download_and_cancel(
    tmp_path: Path, redis_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    family = _font(tmp_path / "fonts")
    settings = {
        "KARAOKE_REDIS_URL": redis_url,
        "KARAOKE_FONTS_DIR": str(tmp_path / "fonts"),
        "KARAOKE_KARAOKE_FONT_NAME": family,
        "KARAOKE_JOBS_DIR": str(tmp_path / "jobs"),
        "KARAOKE_FAST_FAKE_MODE": "true",
        "KARAOKE_OUTPUT_VIDEO_RESOLUTION": "480x270",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        with redis_connection() as redis:
            try:
                assert redis.ping()
            except ConnectionError as exc:
                pytest.fail(str(exc))
        media = tmp_path / "input.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=2",
                str(media),
            ],
            check=True,
        )
        with TestClient(create_app()) as client:
            assert client.get("/health").status_code == 200
            assert client.get(f"/jobs/{uuid4()}").status_code == 404
            form = {"lang": "hi", "lyrics": "आज गीत"}
            files = {"audio": ("input.wav", media.read_bytes(), "audio/wav")}
            submitted = client.post("/jobs", data=form, files=files)
            assert submitted.status_code == 202, submitted.text
            route = f"/jobs/{submitted.json()['job_id']}"
            assert client.get(f"{route}/download").status_code == 409
            for artifact in ("vocals", "instrumental", "lyrics", "subtitles"):
                assert client.get(f"{route}/files/{artifact}").status_code == 409
            _drain_worker()
            assert client.get(route).json()["status"] == "done"
            for artifact in ("vocals", "instrumental"):
                response = client.get(f"{route}/files/{artifact}")
                assert response.status_code == 200
                assert response.headers["content-type"] == "audio/wav"
                assert response.content.startswith(b"RIFF")
                assert f"input_{artifact}.wav" in response.headers["content-disposition"]
                preview = client.get(
                    f"{route}/files/{artifact}?inline=true", headers={"Range": "bytes=0-31"}
                )
                assert preview.status_code == 206
                assert len(preview.content) == 32
                assert preview.headers["content-disposition"].startswith("inline")
            assert client.get(f"{route}/files/lyrics").text == form["lyrics"]
            assert "[Events]" in client.get(f"{route}/files/subtitles").text
            assert client.get(f"{route}/files/state.json").status_code == 422
            events = client.get(f"{route}/events")
            assert events.headers["content-type"].startswith("text/event-stream")
            assert '"status":"done"' in events.text
            assert (
                client.get(f"{route}/download", headers={"Range": "bytes=0-31"}).status_code == 206
            )
            original = client.get(f"{route}/lyrics").json()["lines"][0]["words"][0]
            assert original["display_text"] == "aaj"

            edited = client.patch(
                f"{route}/lyrics",
                json={"words": [{"line_index": 0, "word_index": 0, "text": "Aaj"}]},
            )
            assert edited.status_code == 202, edited.text
            _drain_worker()
            edited_words = client.get(f"{route}/lyrics").json()["lines"][0]["words"]
            assert edited_words[0]["override_text"] == "Aaj"
            assert edited_words[0]["start"] == original["start"]

            queued = client.post("/jobs", data=form, files=files).json()["job_id"]
            assert client.post(f"/jobs/{queued}/cancel").json()["status"] == "cancelled"
            _drain_worker()
            assert client.get(f"/jobs/{queued}").json()["status"] == "cancelled"
    finally:
        get_settings.cache_clear()
