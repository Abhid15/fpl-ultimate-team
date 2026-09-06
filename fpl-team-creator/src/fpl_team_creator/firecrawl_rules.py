from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parents[2] / "data" / "rules"

URLS = [
    "https://fantasy.premierleague.com/help",
    "https://fantasy.premierleague.com/en/help/rules",
    "https://fantasy.premierleague.com/en/help/new",
    "https://fantasy.premierleague.com/en/fixtures/fdr",
    "https://fantasy.premierleague.com/en/the-scout",
    "https://www.premierleague.com/en/latest-player-injuries",
    "https://www.premierleague.com/en/news/2174899/fpl-basics-managing-your-team",
    "https://www.premierleague.com/en/news/2174909/fpl-basics-explained-scoring-points",
    "https://www.premierleague.com/en/news/4679873",
    "https://www.premierleague.com/en/news/4679879/whats-happening-with-fpl-chips-in-202627",
]


def refresh_rules() -> str:
    """Scrape official help/Scout pages. Uses FIRECRAWL_API_KEY; never logs the key."""
    if not os.environ.get("FIRECRAWL_API_KEY"):
        return "Skipped Firecrawl rules refresh (FIRECRAWL_API_KEY not set)."
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    firecrawl = shutil.which("firecrawl") or shutil.which("firecrawl.cmd")
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if firecrawl:
        cmd_base = [firecrawl]
    elif npx:
        cmd_base = [npx, "--yes", "firecrawl-cli"]
    else:
        return "Firecrawl CLI not found (no firecrawl or npx on PATH). API recommendations still work."
    cmd = [
        *cmd_base,
        "scrape",
        *URLS,
        "--wait-for",
        "4000",
        "--only-main-content",
    ]
    env = os.environ.copy()
    try:
        result = subprocess.run(
            cmd,
            cwd=str(RULES_DIR),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return "Firecrawl CLI could not be started. API recommendations still work."
    log = RULES_DIR / "firecrawl-refresh.log"
    log.write_text((result.stdout or "") + "\n" + (result.stderr or ""), encoding="utf-8")
    if result.returncode != 0:
        return f"Firecrawl refresh failed (exit {result.returncode}). See {log.name}. HTML may be in maintenance; FPL API remains source of truth."
    return f"Firecrawl refresh wrote markdown under {RULES_DIR}."
