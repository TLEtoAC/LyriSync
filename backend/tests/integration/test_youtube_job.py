"""Exercise automatic lyrics and download orchestration without external networks/models."""

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from karaoke.api.app import create_app
from karaoke.config import get_settings
from karaoke.errors import KaraokeUserError
from karaoke.jobs.worker import process_job
from tests.integration.test_pipeline import _font

pytestmark = pytest.mark.integration


def test_link_to_karaoke_and_resume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    family = _font(tmp_path / "fonts")
    for key, value in {
        "KARAOKE_JOBS_DIR": str(tmp_path / "jobs"),
        "KARAOKE_FONTS_DIR": str(tmp_path / "fonts"),
        "KARAOKE_KARAOKE_FONT_NAME": family,
        "KARAOKE_FAST_FAKE_MODE": "true",
        "KARAOKE_OUTPUT_VIDEO_RESOLUTION": "480x270",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    try:
        media = tmp_path / "fixture.wav"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(media)],
            check=True,
        )
        dispatches = []
        downloads = []
        transcripts = []

        def enqueue(job_id, dispatch_id):
            dispatches.append((str(job_id), dispatch_id))

        def download(url, destination, settings, **kwargs):
            downloads.append(url)
            shutil.copyfile(media, destination)

        def transcribe(vocals, language, settings, **kwargs):
            assert vocals.is_file()
            transcripts.append(language.value)
            return "Hello world\n"

        monkeypatch.setattr("karaoke.api.routes_jobs.enqueue_job", enqueue)
        monkeypatch.setattr("karaoke.pipeline.download_youtube", download)
        monkeypatch.setattr("karaoke.pipeline.transcribe_vocals", transcribe)
        with TestClient(create_app()) as client:
            data = {
                "lang": "en",
                "source_url": "https://youtu.be/Rs2PIO7ZVxs?si=tracking",
                "auto_lyrics": "true",
            }
            response = client.post("/jobs", data=data)
            assert response.status_code == 202, response.text
            identifier = response.json()["job_id"]
            route = f"/jobs/{identifier}"
            process_job(*dispatches[-1])
            state = client.get(route).json()
            assert state["status"] == "review", state
            assert client.get(f"{route}/download").status_code == 409
            assert client.get(f"{route}/draft").json()["lyrics"] == "Hello world\n"
            assert '"status":"review"' in client.get(f"{route}/events").text
            assert client.post(f"{route}/draft/approve", json={"lyrics": ""}).status_code == 422
            assert (
                client.post(f"{route}/draft/approve", json={"lyrics": "Hello world\n"}).status_code
                == 202
            )
            assert (
                client.post(f"{route}/draft/approve", json={"lyrics": "Hello world"}).status_code
                == 409
            )
            process_job(*dispatches[-1])
            state = client.get(route).json()
            assert state["status"] == "done", state
            assert state["auto_lyrics"] is True
            assert state["progress"] == 1
            assert len(state["stages_completed"]) == 9
            assert client.get(f"{route}/download").content[4:8] == b"ftyp"
            assert client.get(f"{route}/files/lyrics").text == "Hello world\n"
            assert (
                client.patch(
                    f"{route}/lyrics",
                    json={"words": [{"line_index": 0, "word_index": 0, "text": "HELLO"}]},
                ).status_code
                == 202
            )
            process_job(*dispatches[-1])
            assert len(downloads) == len(transcripts) == 1
            assert "HELLO" in client.get(f"{route}/files/subtitles").text
            # Uploads can also request automatic lyrics without pasted text.
            uploaded = client.post(
                "/jobs",
                data={"lang": "en", "auto_lyrics": "true"},
                files={"audio": ("song.wav", media.read_bytes())},
            )
            assert uploaded.status_code == 202
            process_job(*dispatches[-1])
            uploaded_route = f"/jobs/{uploaded.json()['job_id']}"
            assert client.get(uploaded_route).json()["status"] == "review"
            assert client.post(f"{uploaded_route}/cancel").json()["status"] == "cancelled"
            assert (
                client.post(f"{uploaded_route}/draft/approve", json={"lyrics": "Hello"}).status_code
                == 409
            )
            assert len(downloads) == 1 and len(transcripts) == 2
            assert (
                client.post(
                    "/jobs", data=data, files={"audio": ("song.wav", media.read_bytes())}
                ).status_code
                == 422
            )
            assert (
                client.post("/jobs", data={"lang": "en", "auto_lyrics": "true"}).status_code == 422
            )
            assert (
                client.post(
                    "/jobs", data=data | {"source_url": "http://127.0.0.1/secret"}
                ).status_code
                == 422
            )
            assert client.post("/jobs", data=data | {"auto_lyrics": "false"}).status_code == 422

            # A wrong-script transcript remains reviewable instead of failing.
            mismatch = client.post("/jobs", data=data | {"lang": "ml"}).json()["job_id"]
            process_job(*dispatches[-1])
            mismatch_route = f"/jobs/{mismatch}"
            assert client.get(mismatch_route).json()["status"] == "review"
            draft = client.get(f"{mismatch_route}/draft").json()
            assert draft["warning"] and draft["lyrics"] == "Hello world\n"
            assert (
                client.post(f"{mismatch_route}/draft/approve", json={"lyrics": "Hello"}).status_code
                == 422
            )
            assert (
                client.post(f"{mismatch_route}/draft/approve", json={"lyrics": "ദേവി"}).status_code
                == 202
            )
            count = len(transcripts)
            process_job(*dispatches[-1])
            assert client.get(mismatch_route).json()["status"] == "done"
            assert len(transcripts) == count

            # A download failure is terminal and visible through the API.
            def unavailable(*args, **kwargs):
                raise KaraokeUserError("YouTube unavailable")

            monkeypatch.setattr("karaoke.pipeline.download_youtube", unavailable)
            failed = client.post("/jobs", data=data).json()["job_id"]
            with pytest.raises(KaraokeUserError):
                process_job(*dispatches[-1])
            assert client.get(f"/jobs/{failed}").json()["status"] == "failed"
            assert client.get(f"/jobs/{failed}/download").status_code == 409
    finally:
        get_settings.cache_clear()
