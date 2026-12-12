from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from fpl_team_creator.errors import FplError
from fpl_team_creator.schema import PlayerView
from fpl_team_creator.telemetry import span

BASE = "https://fantasy.premierleague.com/api"
CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"
TTL_SECONDS = 6 * 60 * 60
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; FPLUltimateTeam/1.0; personal research)",
    "Accept": "application/json",
}


class FplClient:
    def __init__(self, cache_dir: Path | None = None, ttl: int = TTL_SECONDS) -> None:
        self.cache_dir = cache_dir or CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl
        self.warnings: list[str] = []
        self._bootstrap: dict[str, Any] | None = None
        self._fixtures: list[dict[str, Any]] | None = None

    def _cache_path(self, name: str) -> Path:
        return self.cache_dir / f"{name}.json"

    def _read_cache(self, name: str, ttl: int | None = None) -> Any | None:
        path = self._cache_path(name)
        if not path.exists():
            return None
        if ttl is not None:
            age = time.time() - path.stat().st_mtime
            if age > ttl:
                return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _ttl_for(self, cache_name: str) -> int:
        """Shorter TTL within 24h of the next deadline."""
        if cache_name not in {"bootstrap-static", "fixtures"}:
            return self.ttl
        try:
            bootstrap = self._read_cache("bootstrap-static", self.ttl * 24) or {}
            events = bootstrap.get("events") or []
            nxt = next((e for e in events if e.get("is_next")), None)
            if not nxt:
                nxt = next((e for e in events if e.get("is_current")), None)
            deadline = nxt.get("deadline_time") if nxt else None
            if deadline:
                dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
                hours = (dt - datetime.now(timezone.utc)).total_seconds() / 3600.0
                if 0 < hours <= 24:
                    return 3600
        except Exception:
            pass
        return self.ttl

    def _write_cache(self, name: str, payload: Any) -> None:
        path = self._cache_path(name)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, path)

    def _fetch_once(self, path: str) -> Any:
        url = f"{BASE}{path}"
        try:
            with httpx.Client(headers=HEADERS, timeout=30.0, follow_redirects=True) as client:
                response = client.get(url)
                response.raise_for_status()
                return response.json()
        except httpx.TimeoutException as exc:
            raise FplError(
                "The official FPL API timed out.",
                code="api_timeout",
                hint="Wait a minute and run `python -m fpl_team_creator refresh`.",
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 404:
                raise FplError(
                    "FPL returned 404 for that request.",
                    code="api_not_found",
                    hint="If you passed a Team ID, check it is a public numeric entry ID — not a password or someone else's URL.",
                ) from exc
            raise FplError(
                f"FPL API returned HTTP {status}.",
                code="api_http",
                hint="Try `python -m fpl_team_creator refresh`. If it keeps failing, FPL may be down.",
            ) from exc
        except httpx.HTTPError as exc:
            raise FplError(
                "Could not reach fantasy.premierleague.com.",
                code="api_network",
                hint="Check your internet connection, then retry refresh.",
            ) from exc

    def get_json(self, path: str, cache_name: str | None = None, ttl: int | None = None) -> Any:
        effective_ttl = ttl if ttl is not None else (self._ttl_for(cache_name) if cache_name else self.ttl)
        if cache_name:
            cached = self._read_cache(cache_name, effective_ttl)
            if cached is not None:
                return cached
        last_error: FplError | None = None
        data = None
        for attempt in range(3):
            try:
                with span("fpl_api", path=path, cache=cache_name, attempt=attempt + 1):
                    data = self._fetch_once(path)
                last_error = None
                break
            except FplError as exc:
                last_error = exc
                if exc.code == "api_not_found" or attempt == 2:
                    break
                time.sleep(0.25 * (2 ** attempt))
        if data is None:
            if cache_name:
                stale = self._read_cache(cache_name, ttl=None)
                if stale is not None:
                    message = f"FPL API failed; using stale cache for {cache_name}."
                    self.warnings.append(message)
                    return stale
            if last_error is not None:
                raise last_error
            raise FplError("FPL API request failed.", code="api_network")
        if cache_name:
            self._write_cache(cache_name, data)
        return data

    def bootstrap(self, force: bool = False) -> dict[str, Any]:
        if self._bootstrap is not None and not force:
            return self._bootstrap
        if force:
            path = self._cache_path("bootstrap-static")
            if path.exists():
                path.unlink()
        self._bootstrap = self.get_json("/bootstrap-static/", "bootstrap-static")
        return self._bootstrap

    def fixtures(self, force: bool = False) -> list[dict[str, Any]]:
        if self._fixtures is not None and not force:
            return self._fixtures
        if force:
            path = self._cache_path("fixtures")
            if path.exists():
                path.unlink()
        self._fixtures = self.get_json("/fixtures/", "fixtures")
        return self._fixtures

    def element_summary(self, element_id: int) -> dict[str, Any]:
        return self.get_json(
            f"/element-summary/{element_id}/",
            f"element-{element_id}",
        )

    def event_live(self, event_id: int) -> dict[str, Any]:
        return self.get_json(f"/event/{event_id}/live/", f"live-{event_id}")

    def dream_team(self, event_id: int) -> dict[str, Any]:
        return self.get_json(f"/dream-team/{event_id}/", f"dream-team-{event_id}")

    def entry(self, team_id: int) -> dict[str, Any]:
        return self.get_json(f"/entry/{team_id}/", None)

    def entry_picks(self, team_id: int, event_id: int) -> dict[str, Any]:
        return self.get_json(f"/entry/{team_id}/event/{event_id}/picks/", None)

    def entry_history(self, team_id: int) -> dict[str, Any]:
        return self.get_json(f"/entry/{team_id}/history/", None)

    def entry_transfers(self, team_id: int) -> list[dict[str, Any]]:
        data = self.get_json(f"/entry/{team_id}/transfers/", None)
        return data if isinstance(data, list) else []

    def current_and_next_event(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        events = self.bootstrap().get("events") or []
        current = next((e for e in events if e.get("is_current")), None)
        nxt = next((e for e in events if e.get("is_next")), None)
        if current is None and nxt is None and events:
            nxt = events[0]
        return current, nxt

    def team_map(self) -> dict[int, dict[str, Any]]:
        return {t["id"]: t for t in self.bootstrap().get("teams") or []}

    def players(self) -> list[PlayerView]:
        teams = self.team_map()
        views: list[PlayerView] = []
        for el in self.bootstrap().get("elements") or []:
            team = teams.get(el["team"], {})
            views.append(
                PlayerView(
                    id=el["id"],
                    web_name=el.get("web_name") or "",
                    full_name=f"{el.get('first_name', '')} {el.get('second_name', '')}".strip(),
                    team_id=el["team"],
                    team_short=team.get("short_name") or str(el["team"]),
                    element_type=el["element_type"],
                    now_cost=int(el.get("now_cost") or 0),
                    cost_change_start=int(el.get("cost_change_start") or 0),
                    status=el.get("status") or "a",
                    news=el.get("news") or "",
                    chance_next=_maybe_int(el.get("chance_of_playing_next_round")),
                    minutes=int(el.get("minutes") or 0),
                    starts=int(el.get("starts") or 0),
                    form=_fnum(el.get("form")),
                    ppg=_fnum(el.get("points_per_game")),
                    ep_next=_fnum(el.get("ep_next")),
                    selected_by=_fnum(el.get("selected_by_percent")),
                    xg=_fnum(el.get("expected_goals")),
                    xa=_fnum(el.get("expected_assists")),
                    xgc=_fnum(el.get("expected_goals_conceded")),
                    defensive_contribution=_fnum(
                        el.get("defensive_contribution")
                        or el.get("clearances_blocks_interceptions")
                    ),
                    saves=int(el.get("saves") or 0),
                    xg90=_fnum(el.get("expected_goals_per_90")),
                    xa90=_fnum(el.get("expected_assists_per_90")),
                    xgc90=_fnum(el.get("expected_goals_conceded_per_90")),
                    defcon90=_fnum(el.get("defensive_contribution_per_90")),
                    saves90=_fnum(el.get("saves_per_90")),
                    penalties_order=_maybe_int(el.get("penalties_order")),
                    direct_freekicks_order=_maybe_int(el.get("direct_freekicks_order")),
                    corners_order=_maybe_int(el.get("corners_and_indirect_freekicks_order")),
                    raw=el,
                )
            )
        return views


def _fnum(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _maybe_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
