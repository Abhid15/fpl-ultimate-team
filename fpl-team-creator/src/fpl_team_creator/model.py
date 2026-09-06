from __future__ import annotations

import math
from collections import defaultdict

from fpl_team_creator.schema import PlayerView, Profile
from fpl_team_creator.season_config import get_config

# Minutes-weight for regressing per-90 rates toward position priors (early-season noise).
REGRESSION_TAU = 450.0
PRIOR_XG90 = {1: 0.0, 2: 0.03, 3: 0.12, 4: 0.28}
PRIOR_XA90 = {1: 0.0, 2: 0.04, 3: 0.10, 4: 0.08}
PRIOR_XGC90 = {1: 1.35, 2: 1.35, 3: 0.55, 4: 0.35}
PRIOR_DEFCON90 = {1: 0.0, 2: 4.5, 3: 3.0, 4: 2.0}


def sync_model_from_config(cfg) -> None:
    global REGRESSION_TAU
    REGRESSION_TAU = cfg.regression_tau_minutes


def p_start(player: PlayerView) -> float:
    """Probability of meaningful minutes in the next fixture."""
    if player.status in {"u", "n"}:
        return 0.02
    if player.status in {"i", "s", "d"}:
        if player.chance_next is not None:
            return max(0.05, player.chance_next / 100.0)
        return 0.15
    if player.chance_next is not None:
        return player.chance_next / 100.0
    if player.starts >= 2 or player.minutes >= 135:
        matches = max(player.starts, player.minutes / 90.0, 1.0)
        return min(1.0, max(0.35, player.minutes / (90.0 * matches)))
    if player.starts == 1 or player.minutes >= 45:
        return 0.55
    if player.minutes > 0:
        return 0.35
    # New signing / no minutes yet — use list price as a weak nailedness proxy.
    if player.now_cost >= 75:
        return 0.45
    if player.now_cost >= 60:
        return 0.30
    return 0.20


def _regress_rate(observed: float, minutes: float, prior: float) -> float:
    weight = minutes / (minutes + REGRESSION_TAU)
    return weight * observed + (1.0 - weight) * prior


def _rate90(player: PlayerView, field: str, total_field: str, prior: float) -> float:
    raw = getattr(player, field, 0.0)
    if raw > 0:
        observed = raw
    else:
        total = getattr(player, total_field, 0.0)
        nineties = max(player.minutes / 90.0, float(player.starts), 1.0)
        observed = total / nineties
    return _regress_rate(observed, float(player.minutes), prior)


def _strength(team: dict | None, key: str, default: int = 1000) -> float:
    if not team:
        return default / 1000.0
    return float(team.get(key) or default) / 1000.0


def _fixture_attack_mult(
    player_team: dict | None,
    opp_team: dict | None,
    home: bool,
) -> float:
    att = _strength(player_team, "strength_attack_home" if home else "strength_attack_away")
    opp_def = _strength(opp_team, "strength_defence_away" if home else "strength_defence_home")
    return max(0.75, min(1.35, att / max(opp_def, 0.65)))


def _fixture_cs_mult(
    player_team: dict | None,
    opp_team: dict | None,
    home: bool,
) -> float:
    own_def = _strength(player_team, "strength_defence_home" if home else "strength_defence_away")
    opp_att = _strength(opp_team, "strength_attack_away" if home else "strength_attack_home")
    return max(0.70, min(1.30, own_def / max(opp_att, 0.65)))


def _p_defcon(defcon90: float, p_play: float, threshold: float) -> float:
    expected = max(0.0, defcon90 * p_play)
    if expected <= 0:
        return 0.0
    cdf = 0.0
    for k in range(int(threshold)):
        cdf += (expected ** k) * math.exp(-expected) / math.factorial(k)
    return min(0.85, max(0.0, 1.0 - cdf))


def _set_piece_pts(player: PlayerView, p_play: float) -> float:
    boost = 0.0
    if player.penalties_order == 1:
        boost += 0.22
    elif player.penalties_order == 2:
        boost += 0.06
    if player.direct_freekicks_order == 1:
        boost += 0.08
    elif player.direct_freekicks_order == 2:
        boost += 0.03
    if player.corners_order == 1 and player.element_type in (2, 3):
        boost += 0.04
    return boost * p_play


def _profile_weight(player: PlayerView, profile: Profile) -> float:
    own = player.selected_by
    if profile == "conservative":
        return 1.0 + min(own, 40.0) / 200.0
    if profile == "differential":
        return 1.0 + max(0.0, 20.0 - own) / 80.0
    return 1.0


def upcoming_fixtures_for_team(
    fixtures: list[dict],
    team_id: int,
    next_event: int,
    horizon: int,
) -> list[dict]:
    """All fixtures in gameweeks [next_event, next_event + horizon)."""
    target_events = set(range(next_event, next_event + horizon))
    upcoming: list[dict] = []
    for fx in sorted(fixtures, key=lambda f: (f.get("event") or 999, f.get("id") or 0)):
        event = fx.get("event")
        if event not in target_events:
            continue
        if fx.get("finished"):
            continue
        if fx.get("team_h") == team_id or fx.get("team_a") == team_id:
            upcoming.append(fx)
    return upcoming


def expected_points_for_fixture(
    player: PlayerView,
    fixture: dict,
    profile: Profile,
    teams: dict[int, dict],
) -> float:
    p_play = p_start(player)
    weight = _profile_weight(player, profile)
    if p_play < 0.05:
        return player.ep_next * 0.1 * weight

    home = fixture.get("team_h") == player.team_id
    player_team = teams.get(player.team_id)
    opp_id = fixture.get("team_a") if home else fixture.get("team_h")
    opp_team = teams.get(opp_id or -1)
    pos = player.element_type
    cfg = get_config()
    goal_pts_map = cfg.goal_points
    cs_pts_map = cfg.cs_points

    xg90 = _rate90(player, "xg90", "xg", PRIOR_XG90[pos])
    xa90 = _rate90(player, "xa90", "xa", PRIOR_XA90[pos])
    xgc90 = _rate90(player, "xgc90", "xgc", PRIOR_XGC90[pos])
    defcon90 = _rate90(player, "defcon90", "defensive_contribution", PRIOR_DEFCON90[pos])
    saves90 = _rate90(player, "saves90", "saves", 2.5 if pos == 1 else 0.0)

    att_mult = _fixture_attack_mult(player_team, opp_team, home)
    cs_mult = _fixture_cs_mult(player_team, opp_team, home)

    minutes_pts = 1.7 * p_play
    goal_pts = xg90 * p_play * goal_pts_map[pos] * att_mult
    assist_pts = xa90 * p_play * 3.0 * att_mult
    cs_p = max(0.05, min(0.55, 0.42 * cs_mult - 0.10 * xgc90))
    cs_pts = cs_p * p_play * cs_pts_map[pos]
    concede_pts = 0.0
    if pos in (1, 2):
        concede_pts = -0.5 * xgc90 * p_play
    defcon_pts = 0.0
    if cfg.defcon_enabled and pos != 1 and pos in cfg.defcon_threshold:
        def_thresh = cfg.defcon_threshold[pos]
        defcon_pts = cfg.defcon_points.get(pos, 2) * _p_defcon(defcon90, p_play, def_thresh)
    save_pts = 0.0
    if pos == 1:
        save_pts = saves90 / 3.0 * p_play
    set_piece_pts = _set_piece_pts(player, p_play)
    bonus = 0.15 * p_play * (1.0 + player.form / 10.0)

    raw = (
        minutes_pts
        + goal_pts
        + assist_pts
        + cs_pts
        + concede_pts
        + defcon_pts
        + save_pts
        + set_piece_pts
        + bonus
    )
    return max(0.0, raw * weight)


def gw1_xpts(player: PlayerView) -> float:
    if player.xpts_horizon:
        return player.xpts_horizon[0]
    return player.xpts


def gw1_captain_score(player: PlayerView) -> float:
    return gw1_xpts(player) * p_start(player)


def score_players(
    players: list[PlayerView],
    fixtures: list[dict],
    next_event: int,
    horizon: int,
    profile: Profile = "balanced",
    teams: dict[int, dict] | None = None,
) -> list[PlayerView]:
    teams = teams or {}
    by_team: dict[int, list[dict]] = defaultdict(list)
    team_ids = {p.team_id for p in players}
    for tid in team_ids:
        by_team[tid] = upcoming_fixtures_for_team(fixtures, tid, next_event, horizon)

    ep_blend = 0.35

    for player in players:
        fx_list = by_team[player.team_id]
        weight = _profile_weight(player, profile)
        if not fx_list:
            player.xpts_horizon = [max(0.0, player.ep_next * weight)]
        else:
            player.xpts_horizon = [
                expected_points_for_fixture(player, f, profile, teams) for f in fx_list
            ]
            # FPL ep_next is a single-gameweek estimate — blend once into the first GW block.
            if player.xpts_horizon:
                first_event = fx_list[0].get("event")
                for i, f in enumerate(fx_list):
                    if f.get("event") == first_event:
                        player.xpts_horizon[i] += ep_blend * player.ep_next * weight
                        break
        player.p_start = p_start(player)
        player.xpts = sum(player.xpts_horizon)
    return players
