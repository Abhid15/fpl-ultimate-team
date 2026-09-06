from __future__ import annotations

import os
from pathlib import Path

import httpx

from fpl_team_creator.schema import PlayerView
from fpl_team_creator.season_config import get_config

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"


def apply_api_football_injuries(players: list[PlayerView]) -> list[str]:
    """Optional overlay. Needs API_FOOTBALL_KEY. 100 req/day free tier — one cached pull."""
    key = os.environ.get("API_FOOTBALL_KEY") or os.environ.get("API_SPORTS_KEY")
    if not key:
        return ["API-Football overlay skipped (set API_FOOTBALL_KEY for injuries/lineups)."]

    cache = CACHE_DIR / "api-football-injuries.json"
    notes: list[str] = []
    payload = None
    if cache.exists():
        import json
        import time

        if time.time() - cache.stat().st_mtime < 12 * 60 * 60:
            payload = json.loads(cache.read_text(encoding="utf-8"))
            notes.append("API-Football injuries loaded from cache.")
    if payload is None:
        headers = {"x-apisports-key": key}
        cfg = get_config()
        season = os.environ.get("API_FOOTBALL_SEASON") or str(cfg.api_football_season or "")
        if not season:
            season = "2024"
        url = "https://v3.football.api-sports.io/injuries"
        with httpx.Client(timeout=30.0) as client:
            response = client.get(
                url, headers=headers, params={"league": 39, "season": season}
            )
            response.raise_for_status()
            payload = response.json()
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        import json

        cache.write_text(json.dumps(payload), encoding="utf-8")
        notes.append("API-Football injuries fetched (cached 12h).")

    injured_names: set[str] = set()
    for row in payload.get("response") or []:
        player = (row.get("player") or {}).get("name") or ""
        if player:
            injured_names.add(player.lower())
    flagged = 0
    for p in players:
        hay = f"{p.web_name} {p.full_name}".lower()
        if any(n in hay or p.web_name.lower() in n for n in injured_names):
            if p.status == "a" and p.chance_next is None:
                p.chance_next = 25
                p.news = (p.news + " [api-football injury overlay]").strip()
                flagged += 1
    notes.append(f"API-Football overlay flagged {flagged} players.")
    return notes
