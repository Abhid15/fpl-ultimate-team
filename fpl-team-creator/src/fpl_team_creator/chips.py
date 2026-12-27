"""Chip planner: blanks, doubles, and a value for each chip over the next gameweeks.

First-half chips can only be played through chip_half_last_gw. Free Hit cannot
be played in GW1, and a Free Hit in the last week of the first half blocks the
first week of the second half.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fpl_team_creator.model import attach_goal_rates, clean_sheet_probability, gw_xpts
from fpl_team_creator.optimize import GW_DECAY, select_xi
from fpl_team_creator.schema import ChipState, PlayerView
from fpl_team_creator.season_config import SeasonConfig, get_config

# FPL does not allow Free Hit in the first gameweek of the season.
FH_BANNED_GWS = {1}
CHIP_FIELDS = ("wildcard", "free_hit", "bench_boost", "triple_captain")


def _half(gameweek: int, cfg: SeasonConfig) -> str:
    return "first" if gameweek <= cfg.chip_half_last_gw else "second"


def scan_fixture_weeks(
    fixtures: list[dict],
    team_ids: list[int],
    start: int,
    horizon: int,
    total_gameweeks: int,
) -> list[dict[str, Any]]:
    """Count blanks and doubles. A gameweek with no rows is unscheduled, not a blank."""
    weeks = []
    last = min(start + horizon - 1, total_gameweeks)
    ids = list(team_ids)
    for gameweek in range(start, last + 1):
        counts: dict[int, int] = defaultdict(int)
        scheduled = False
        for fixture in fixtures:
            if fixture.get("event") != gameweek or fixture.get("finished"):
                continue
            scheduled = True
            for side in ("team_h", "team_a"):
                team_id = fixture.get(side)
                if team_id in counts or team_id in ids:
                    counts[int(team_id)] += 1
        if not scheduled:
            blanks = doubles = 0
        else:
            blanks = sum(1 for team_id in ids if counts.get(team_id, 0) == 0)
            doubles = sum(1 for team_id in ids if counts.get(team_id, 0) >= 2)
        weeks.append(
            {
                "gameweek": gameweek,
                "scheduled": scheduled,
                "blanks": blanks,
                "doubles": doubles,
                "values": {"bench_boost": 0.0, "triple_captain": 0.0, "free_hit": 0.0},
            }
        )
    return weeks


def _fixture_label(player: PlayerView, fixtures: list[dict], gameweek: int, teams: dict[int, dict]) -> tuple[str, dict | None, bool]:
    for fixture in fixtures:
        if fixture.get("event") != gameweek or fixture.get("finished"):
            continue
        if fixture.get("team_h") == player.team_id:
            opp = teams.get(fixture.get("team_a") or -1) or {}
            return f"H {opp.get('short_name') or fixture.get('team_a')}", fixture, True
        if fixture.get("team_a") == player.team_id:
            opp = teams.get(fixture.get("team_h") or -1) or {}
            return f"A {opp.get('short_name') or fixture.get('team_h')}", fixture, False
    return "blank", None, False


def _bench_breakdown(
    bench: list[PlayerView],
    gameweek: int,
    fixtures: list[dict],
    teams: dict[int, dict],
    score,
) -> list[dict[str, Any]]:
    rows = []
    for player in bench:
        label, fixture, home = _fixture_label(player, fixtures, gameweek, teams)
        own = teams.get(player.team_id)
        opp_id = None
        if fixture is not None:
            opp_id = fixture.get("team_a") if home else fixture.get("team_h")
        opp = teams.get(opp_id or -1) if opp_id else None
        cs = None
        if fixture is not None and player.element_type in (1, 2):
            cs = round(clean_sheet_probability(own, opp, home, fixture), 3)
        rows.append(
            {
                "name": player.web_name,
                "team": player.team_short,
                "fixture": label,
                "xpts": round(score(player), 2),
                "clean_sheet": cs,
            }
        )
    return rows


def fill_chip_values(
    weeks: list[dict[str, Any]],
    squad: list[PlayerView],
    fixtures: list[dict] | None = None,
    teams: dict[int, dict] | None = None,
) -> None:
    """BB is bench xP. TC is the extra captain multiple. FH is XI points lost to blanks."""
    fixtures = fixtures or []
    teams = teams or {}
    for index, week in enumerate(weeks):
        if not week["scheduled"]:
            continue
        score = lambda player, index=index: gw_xpts(player, index)
        xi, bench = select_xi(squad, score_of=score) if len(squad) >= 11 else (list(squad), [])
        bench_pts = sum(score(p) for p in bench)
        captain = max((score(p) for p in xi), default=0.0)
        # Free Hit value is the points the current XI loses to blanks, not the
        # gap to an unconstrained dream team (that gap is large every week).
        free_hit = 0.0
        for player in xi:
            pts = score(player)
            if pts < 1.0:
                free_hit += 3.5 - pts
        week["values"] = {
            "bench_boost": round(bench_pts, 2),
            "triple_captain": round(captain, 2),
            "free_hit": round(free_hit, 2),
        }
        week["bench"] = _bench_breakdown(bench, int(week["gameweek"]), fixtures, teams, score)


def sets_available(chips: ChipState, gameweek: int, cfg: SeasonConfig) -> dict[str, dict[str, bool]]:
    current = {name: bool(getattr(chips, name)) for name in CHIP_FIELDS}
    fresh = {name: True for name in CHIP_FIELDS}
    if gameweek <= cfg.chip_half_last_gw and chips.half == "first":
        return {"first": current, "second": fresh}
    if chips.half == "second" or gameweek > cfg.chip_half_last_gw:
        first = {name: False for name in CHIP_FIELDS}
        second = current if chips.half == "second" else fresh
        return {"first": first, "second": second}
    return {"first": current, "second": fresh}


def _wildcard_value(weeks: list[dict[str, Any]], gameweek: int) -> float:
    total = 0.0
    for later in weeks:
        if later["gameweek"] < gameweek or not later["scheduled"]:
            continue
        steps = later["gameweek"] - gameweek
        total += (GW_DECAY ** steps) * float(later["values"].get("free_hit") or 0.0)
    return total


def assign_plays(
    weeks: list[dict[str, Any]],
    availability: dict[str, dict[str, bool]],
    cfg: SeasonConfig,
    blocked_fh: set[int] | None = None,
) -> list[dict[str, Any]]:
    """One chip per gameweek. FH in the half-boundary pair cannot both be used.

    Wildcard is recommended on the earliest legal week only when the horizon
    gap is large. It does not compete point-for-point with a single captain spike.
    """
    blocked = set(blocked_fh or ()) | set(FH_BANNED_GWS)
    pair = {cfg.chip_half_last_gw, cfg.chip_half_second_start_gw}
    used_gw: set[int] = set()
    plays: list[dict[str, Any]] = []
    for half in ("first", "second"):
        if not availability.get(half, {}).get("wildcard", False):
            continue
        legal = [
            w for w in weeks
            if w["scheduled"] and _half(int(w["gameweek"]), cfg) == half
        ]
        if not legal:
            continue
        earliest = min(legal, key=lambda w: w["gameweek"])
        value = _wildcard_value(weeks, int(earliest["gameweek"]))
        if value < 8.0:
            continue
        plays.append(
            {
                "chip": "wildcard",
                "half": half,
                "gameweek": int(earliest["gameweek"]),
                "value": round(value, 2),
            }
        )
        used_gw.add(int(earliest["gameweek"]))

    # Free Hit needs a real blank. Bench Boost needs a bench that actually scores.
    floors = {"bench_boost": 2.0, "triple_captain": 0.0, "free_hit": 4.0}
    candidates: list[tuple[float, int, str, str]] = []
    for week in weeks:
        if not week["scheduled"]:
            continue
        gameweek = int(week["gameweek"])
        half = _half(gameweek, cfg)
        for chip in ("bench_boost", "triple_captain", "free_hit"):
            if not availability.get(half, {}).get(chip, False):
                continue
            if chip == "free_hit" and gameweek in blocked:
                continue
            value = float(week["values"].get(chip) or 0.0)
            if value < floors[chip]:
                continue
            candidates.append((value, gameweek, half, chip))
    candidates.sort(key=lambda row: (-row[0], row[1]))
    used_chip: set[tuple[str, str]] = set()
    for value, gameweek, half, chip in candidates:
        if (chip, half) in used_chip or gameweek in used_gw:
            continue
        if chip == "free_hit" and gameweek in blocked:
            continue
        plays.append({"chip": chip, "half": half, "gameweek": gameweek, "value": round(value, 2)})
        used_gw.add(gameweek)
        used_chip.add((chip, half))
        if chip == "free_hit" and gameweek in pair:
            blocked |= {gw for gw in pair if gw != gameweek}
    plays.sort(key=lambda row: (row["gameweek"], row["chip"]))
    return plays


def plan_chips(
    *,
    squad: list[PlayerView],
    fixtures: list[dict],
    team_ids: list[int],
    next_event: int,
    chips: ChipState,
    horizon: int = 8,
    cfg: SeasonConfig | None = None,
    teams: dict[int, dict] | None = None,
    players: list[PlayerView] | None = None,
) -> dict[str, Any]:
    cfg = cfg or get_config()
    horizon = max(1, min(8, horizon))
    weeks = scan_fixture_weeks(fixtures, team_ids, next_event, horizon, cfg.total_gameweeks)
    if teams and players:
        teams = attach_goal_rates(players, teams)
    fill_chip_values(weeks, squad, fixtures, teams)
    availability = sets_available(chips, next_event, cfg)
    blocked = set(chips.free_hit_blocked_gws or [])
    plays = assign_plays(weeks, availability, cfg, blocked)
    warnings: list[str] = []
    if next_event <= cfg.chip_half_last_gw and any(availability["first"].values()):
        warnings.append(
            f"First-half chips must be played by the GW{cfg.chip_half_last_gw} deadline or they expire."
        )
    if next_event > cfg.chip_half_last_gw and chips.half == "first":
        warnings.append(
            f"The first chip set expired at the GW{cfg.chip_half_last_gw} deadline."
        )
    if cfg.chip_half_second_start_gw in blocked or cfg.chip_half_last_gw in set(chips.free_hit_blocked_gws or []):
        warnings.append(
            f"Free Hit cannot be played in GW{cfg.chip_half_second_start_gw} "
            f"because it was used in GW{cfg.chip_half_last_gw}."
        )
    doubles = [w["gameweek"] for w in weeks if w["doubles"] >= 4]
    blanks = [w["gameweek"] for w in weeks if w["blanks"] >= 6]
    near_tie = bench_boost_near_tie(weeks)
    if near_tie:
        warnings.append(near_tie["note"])
    return {
        "ok": True,
        "schema_version": 1,
        "next_gameweek": next_event,
        "weeks": weeks,
        "plays": plays,
        "blank_gameweeks": blanks,
        "double_gameweeks": doubles,
        "warnings": warnings,
        "bench_boost_near_tie": near_tie,
    }


def bench_boost_near_tie(weeks: list[dict[str, Any]], gap: float = 2.0) -> dict[str, Any] | None:
    """Flag Bench Boost when the top two weeks are within `gap` expected points."""
    ranked = [
        week for week in weeks
        if week.get("scheduled") and float(week.get("values", {}).get("bench_boost") or 0.0) > 0
    ]
    ranked.sort(key=lambda week: (-float(week["values"]["bench_boost"]), week["gameweek"]))
    if len(ranked) < 2:
        return None
    best, second = ranked[0], ranked[1]
    delta = float(best["values"]["bench_boost"]) - float(second["values"]["bench_boost"])
    if delta > gap:
        return None
    return {
        "weeks": [best["gameweek"], second["gameweek"]],
        "gap": round(delta, 2),
        "note": (
            f"Bench Boost is a near-tie: GW{best['gameweek']} "
            f"{best['values']['bench_boost']:.1f} vs GW{second['gameweek']} "
            f"{second['values']['bench_boost']:.1f} (gap {delta:.1f}). "
            "Compare the bench fixtures and clean-sheet chances before choosing."
        ),
        "breakdown": {
            str(best["gameweek"]): best.get("bench") or [],
            str(second["gameweek"]): second.get("bench") or [],
        },
    }


def format_plan(plan: dict[str, Any]) -> str:
    lines = [f"Chip plan from GW{plan['next_gameweek']}"]
    for week in plan["weeks"]:
        if not week["scheduled"]:
            lines.append(f"GW{week['gameweek']}: fixtures not published")
            continue
        values = week["values"]
        lines.append(
            f"GW{week['gameweek']}: blanks {week['blanks']}, doubles {week['doubles']}, "
            f"BB {values['bench_boost']:.1f}, TC {values['triple_captain']:.1f}, "
            f"FH {values['free_hit']:.1f}"
        )
    if plan["plays"]:
        lines.append("Play:")
        for play in plan["plays"]:
            lines.append(
                f"- {play['chip']} ({play['half']} half) in GW{play['gameweek']} "
                f"(value {play['value']:.1f})"
            )
    else:
        lines.append("No chip stands out in this window.")
    tie = plan.get("bench_boost_near_tie")
    if tie:
        lines.append(tie["note"])
        for gameweek in tie["weeks"]:
            rows = tie["breakdown"].get(str(gameweek)) or []
            bits = []
            for row in rows:
                cs = "" if row.get("clean_sheet") is None else f", CS {row['clean_sheet']:.0%}"
                bits.append(f"{row['name']} {row['fixture']} {row['xpts']:.1f}{cs}")
            lines.append(f"GW{gameweek} bench: " + "; ".join(bits))
    for warning in plan["warnings"]:
        if tie and warning == tie["note"]:
            continue
        lines.append(warning)
    return "\n".join(lines)
