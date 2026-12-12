"""Run the FPL Ultimate Team CLI from the skill directory."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "fpl-team-creator"


def main() -> int:
    if not (ROOT / "src" / "fpl_team_creator").is_dir():
        print(f"FPL package not found at {ROOT}", file=sys.stderr)
        return 1
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    extra = str(ROOT / "src")
    previous = env.get("PYTHONPATH")
    env["PYTHONPATH"] = extra if not previous else extra + os.pathsep + previous
    return subprocess.call(
        [sys.executable, "-m", "fpl_team_creator", *sys.argv[1:]],
        cwd=str(ROOT),
        env=env,
    )


if __name__ == "__main__":
    raise SystemExit(main())
