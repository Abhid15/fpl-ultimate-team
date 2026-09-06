"""Run the FPL Ultimate Team CLI from the skill directory."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "fpl-team-creator"


def main() -> int:
    env = os.environ.copy()
    extra = str(ROOT / "src")
    env["PYTHONPATH"] = extra + ((";" + env["PYTHONPATH"]) if env.get("PYTHONPATH") else "")
    return subprocess.call(
        [sys.executable, "-m", "fpl_team_creator", *sys.argv[1:]],
        cwd=str(ROOT),
        env=env,
    )


if __name__ == "__main__":
    raise SystemExit(main())
