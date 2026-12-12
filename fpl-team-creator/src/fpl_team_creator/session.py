"""Last-run session so the skill can reuse squad/report paths in one conversation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SESSION_PATH = ROOT / "data" / "session.json"


def read_session(path: Path | None = None) -> dict[str, Any]:
    target = path or SESSION_PATH
    if not target.is_file():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_session(payload: dict[str, Any], path: Path | None = None) -> Path:
    target = path or SESSION_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        **payload,
    }
    target.write_text(json.dumps(body, indent=2), encoding="utf-8")
    return target
