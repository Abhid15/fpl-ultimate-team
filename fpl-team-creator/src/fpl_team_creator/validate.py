from __future__ import annotations

from collections import Counter

from fpl_team_creator.rules import MAX_PER_CLUB, SQUAD_COUNTS, XI_MIN
from fpl_team_creator.schema import PlayerView


def validate_squad(players: list[PlayerView] | None) -> list[str]:
    errors: list[str] = []
    roster = players or []
    if len(roster) != 15:
        errors.append(f"Squad must have 15 players, got {len(roster)}")
    counts = Counter(p.element_type for p in roster)
    for pos, need in SQUAD_COUNTS.items():
        if counts.get(pos, 0) != need:
            errors.append(f"Position {pos} needs {need}, got {counts.get(pos, 0)}")
    clubs = Counter(p.team_id for p in roster)
    for team_id, n in clubs.items():
        if n > MAX_PER_CLUB:
            errors.append(f"Club {team_id} has {n} players (max {MAX_PER_CLUB})")
    return errors


def validate_xi(xi: list[PlayerView] | None) -> list[str]:
    errors: list[str] = []
    eleven = xi or []
    if len(eleven) != 11:
        errors.append(f"XI must have 11 players, got {len(eleven)}")
    counts = Counter(p.element_type for p in eleven)
    if counts.get(1, 0) != 1:
        errors.append("XI must have exactly 1 goalkeeper")
    for pos, need in XI_MIN.items():
        if pos == 1:
            continue
        if counts.get(pos, 0) < need:
            errors.append(f"XI position {pos} needs at least {need}")
    return errors
