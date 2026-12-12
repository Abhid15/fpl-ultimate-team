"""Structured JSON logs + timers. Default UI stays quiet; --debug / FPL_DEBUG prints lines."""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from fpl_team_creator.errors import FplError

ROOT = Path(__file__).resolve().parents[2]
LOG_PATH = ROOT / "data" / "logs" / "skill.jsonl"

_DEBUG = False
_QUIET_PROGRESS = False


def configure(*, debug: bool | None = None, quiet_progress: bool | None = None) -> None:
    global _DEBUG, _QUIET_PROGRESS
    if debug is None:
        debug = os.environ.get("FPL_DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}
    if quiet_progress is None:
        quiet_progress = os.environ.get("FPL_QUIET_PROGRESS", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
    _DEBUG = bool(debug)
    _QUIET_PROGRESS = bool(quiet_progress)


def debug_enabled() -> bool:
    return _DEBUG


def emit(event: str, *, ok: bool = True, **fields: Any) -> None:
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "ok": ok,
        **{k: v for k, v in fields.items() if v is not None},
    }
    line = json.dumps(payload, default=str)
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    if _DEBUG:
        print(line, file=sys.stderr)


def progress(message: str) -> None:
    if not _QUIET_PROGRESS:
        print(f"[fpl] {message}", file=sys.stderr)


@contextmanager
def span(event: str, **fields: Any) -> Iterator[None]:
    started = time.perf_counter()
    emit(f"{event}.start", **fields)
    try:
        yield
    except FplError as exc:
        emit(
            f"{event}.end",
            ok=False,
            code=exc.code,
            ms=round((time.perf_counter() - started) * 1000, 1),
            **fields,
        )
        raise
    except Exception as exc:
        emit(
            f"{event}.end",
            ok=False,
            error=type(exc).__name__,
            ms=round((time.perf_counter() - started) * 1000, 1),
            **fields,
        )
        raise
    else:
        emit(f"{event}.end", ms=round((time.perf_counter() - started) * 1000, 1), **fields)


configure()
