"""A failed atomic writer cannot publish partial state."""

import json
from pathlib import Path

import pytest

from karaoke.jobs.store import atomic_output, write_json

pytestmark = pytest.mark.unit


def test_reader_sees_previous_state_until_successful_rename(tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    write_json(state, {"complete": False})

    with pytest.raises(RuntimeError, match="interrupted"), atomic_output(state) as temporary:
        temporary.write_text('{"complete":', encoding="utf-8")
        assert json.loads(state.read_text(encoding="utf-8")) == {"complete": False}
        raise RuntimeError("interrupted")

    assert json.loads(state.read_text(encoding="utf-8")) == {"complete": False}
    assert list(tmp_path.iterdir()) == [state]
    write_json(state, {"complete": True})
    assert json.loads(state.read_text(encoding="utf-8")) == {"complete": True}
