import json

from fpl_team_creator.envload import load_dotenv
from fpl_team_creator.session import read_session, write_session
from fpl_team_creator.telemetry import configure, emit, span


def test_load_dotenv_does_not_override(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("FPL_DEBUG=1\nALREADY=fromfile\n", encoding="utf-8")
    monkeypatch.setenv("ALREADY", "fromenv")
    loaded = load_dotenv(env_file, override=False)
    assert loaded["FPL_DEBUG"] == "1"
    assert loaded["ALREADY"] == "fromfile"
    import os

    assert os.environ["ALREADY"] == "fromenv"


def test_session_roundtrip(tmp_path):
    path = tmp_path / "session.json"
    write_session({"mode": "transfers", "gameweek": 5}, path=path)
    data = read_session(path)
    assert data["mode"] == "transfers"
    assert data["gameweek"] == 5
    assert "updated_at" in data
    assert read_session(tmp_path / "missing.json") == {}


def test_telemetry_jsonl(tmp_path, monkeypatch):
    log = tmp_path / "skill.jsonl"
    monkeypatch.setattr("fpl_team_creator.telemetry.LOG_PATH", log)
    configure(debug=False, quiet_progress=True)
    emit("unit", ok=True, ms=1.2)
    with span("work"):
        pass
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(line)["event"] for line in lines]
    assert "unit" in events
    assert "work.start" in events
    assert "work.end" in events
    for line in lines:
        payload = json.loads(line)
        assert "ts" in payload
        assert "ok" in payload
