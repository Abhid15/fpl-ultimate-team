from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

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


# How far official FDR (1 easy … 5 hard, 3 average) moves a multiplier per step.
# Large enough that an easy fixture and a hard one do not collapse to the same xP
# when attack/defence strengths are missing and the ratio hits a cap.
FDR_STEP = 0.10
STRENGTH_WARNING = (
    "FPL attack and defence strengths are 0 for every club, so fixture multipliers "
    "use official difficulty ratings and team xG instead of those API fields."
)


_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_RETURN_RE = re.compile(r"expected back (\d{1,2}) ([A-Za-z]{3})", re.IGNORECASE)


def unknown_return(player: PlayerView) -> bool:
    return "unknown return" in (player.news or "").lower()


def is_long_term_absent(player: PlayerView) -> bool:
    """Do not buy. Owned copies stay so they can be sold."""
    if player.status in {"u", "n"} or unknown_return(player):
        return True
    if player.status in {"i", "s"} and player.chance_next == 0 and "expected back" not in (player.news or "").lower():
        return True
    return False


def return_date(player: PlayerView, today: date | None = None) -> date | None:
    """Parse 'Expected back 27 Dec'. Year rolls forward if that day already passed."""
    match = _RETURN_RE.search(player.news or "")
    if not match:
        return None
    day = int(match.group(1))
    month = _MONTHS.get(match.group(2).lower())
    if not month:
        return None
    today = today or date.today()
    try:
        back = date(today.year, month, day)
    except ValueError:
        return None
    if back < today - timedelta(days=21):
        try:
            back = date(today.year + 1, month, day)
        except ValueError:
            return None
    return back


def kickoff_date(fixture: dict | None) -> date | None:
    if not fixture:
        return None
    raw = fixture.get("kickoff_time")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _availability(player: PlayerView) -> float:
    """Chance of being fit for the next match. 100% fit is not the same as nailed."""
    if player.status in {"u", "n"} or unknown_return(player):
        return 0.02
    flagged = player.status in {"i", "s", "d"}
    if flagged or (player.chance_next is not None and player.chance_next < 100):
        if player.chance_next is None:
            return 0.15 if flagged else 1.0
        if player.chance_next <= 0:
            return 0.02
        return player.chance_next / 100.0
    return 1.0


def start_rate(player: PlayerView) -> float:
    """How often they start when they are actually available.

    Minutes per appearance treats a rare starter as nailed. Share of team games
    does not: 2 starts in 14 is about 0.14, not 1.0.
    """
    if player.minutes <= 0 and player.starts <= 0:
        if player.now_cost >= 75:
            return 0.45
        if player.now_cost >= 60:
            return 0.30
        return 0.20

    games = int(player.team_matches or 0)
    if games >= 3:
        share = player.minutes / (90.0 * games)
        rate = player.starts / float(games)
        chance = min(1.0, 0.7 * rate + 0.3 * share)
        if player.starts <= 2 and games >= 8:
            chance = min(chance, rate + 0.05)
        # A fit regular who has missed at most one team game is not a rotation
        # risk. One absence (rest, knock, suspension already served) is normal.
        missed = games - player.starts
        if player.starts >= 8 and missed <= 1 and rate >= 0.85:
            chance = max(chance, 0.94)
        return max(0.02, min(0.98, chance))

    if player.starts >= 2 or player.minutes >= 135:
        matches = max(player.starts, player.minutes / 90.0, 1.0)
        return min(1.0, max(0.35, player.minutes / (90.0 * matches)))
    if player.starts == 1 or player.minutes >= 45:
        return 0.55
    if player.minutes > 0:
        return 0.35
    return 0.20


def p_start(player: PlayerView) -> float:
    """Probability of a start in the next fixture, including the injury flag."""
    return max(0.02, min(0.98, _availability(player) * start_rate(player)))


def playing_probability(player: PlayerView, fixture: dict | None, today: date | None = None) -> float:
    """Start probability for one fixture. A dated return only blanks matches before it."""
    if unknown_return(player) or player.status in {"u", "n"}:
        return 0.02
    back = return_date(player, today)
    kick = kickoff_date(fixture)
    if back is not None and kick is not None:
        if kick < back:
            return 0.02
        return start_rate(player)
    return p_start(player)


def price_nudge(player: PlayerView) -> float:
    """Small tie-break from FPL price projections. Not added into reported xP.

    Likelihood runs about -5 (falling) to +5 (rising). Capped so a price
    guess cannot outweigh a real points gap.
    """
    raw = player.raw or {}
    like = None
    projections = raw.get("price_change_projections") or []
    if isinstance(projections, list) and projections and isinstance(projections[0], dict):
        like = projections[0].get("likelihood")
    if like is None:
        like = raw.get("price_change_hourly_rate")
    try:
        like_n = int(like)
    except (TypeError, ValueError):
        return 0.0
    return max(-0.4, min(0.4, 0.08 * like_n))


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


def _positive_strength(team: dict | None, key: str) -> float | None:
    """Attack/defence strength on the 1000=average scale, or None when missing/zero."""
    if not team:
        return None
    raw = team.get(key)
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    if value <= 10:
        # 1–5 overall scale, not the 1000-point attack/defence scale.
        return value / 3.0
    return value / 1000.0


def attack_defence_degenerate(teams: dict[int, dict] | None) -> bool:
    """True when every club is missing usable attack/defence strengths (this season: all 0)."""
    if not teams:
        return True
    keys = (
        "strength_attack_home",
        "strength_attack_away",
        "strength_defence_home",
        "strength_defence_away",
    )
    saw_team = False
    for team in teams.values():
        if not isinstance(team, dict):
            continue
        saw_team = True
        for key in keys:
            raw = team.get(key)
            try:
                if raw is not None and float(raw) > 0:
                    return False
            except (TypeError, ValueError):
                continue
    return saw_team


def _fdr(fixture: dict | None, home: bool) -> int | None:
    if not fixture:
        return None
    raw = fixture.get("team_h_difficulty" if home else "team_a_difficulty")
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _fdr_mult(fdr: int | None) -> float:
    if fdr is None:
        return 1.0
    return max(0.70, min(1.35, 1.0 + FDR_STEP * (3 - fdr)))


def _clamp_mult(value: float, lo: float = 0.70, hi: float = 1.35) -> float:
    return max(lo, min(hi, value))


def _fixture_attack_mult(
    player_team: dict | None,
    opp_team: dict | None,
    home: bool,
    fixture: dict | None = None,
) -> float:
    att = _positive_strength(player_team, "strength_attack_home" if home else "strength_attack_away")
    opp_def = _positive_strength(opp_team, "strength_defence_away" if home else "strength_defence_home")
    fdr_mult = _fdr_mult(_fdr(fixture, home))
    if att is None or opp_def is None:
        return fdr_mult
    base = _clamp_mult(att / max(opp_def, 0.65), 0.70, 1.50)
    # Clamp the strength ratio first, then let FDR move it. A single cap on the
    # product was pinning every elite attacker to the same number.
    return _clamp_mult(base * fdr_mult, 0.55, 1.70)


LEAGUE_GOALS = 1.35
HOME_CONCEDE = 0.90
AWAY_CONCEDE = 1.10


def attach_goal_rates(players: list[PlayerView], teams: dict[int, dict]) -> dict[int, dict]:
    """Team goals for and against per game, from player xG and goalkeeper xGC."""
    out = {tid: dict(team) for tid, team in teams.items()}
    by_team: dict[int, list[PlayerView]] = defaultdict(list)
    for player in players:
        by_team[player.team_id].append(player)
    for tid, group in by_team.items():
        games = max((int(p.team_matches or 0) for p in group), default=0)
        if games < 3:
            most = max((p.minutes for p in group), default=0)
            games = max(int(most / 90), 1)
        xg = sum(p.xg for p in group)
        gks = [p for p in group if p.element_type == 1 and p.xgc > 0]
        xgc = sum(p.xgc for p in gks) if gks else sum(p.xgc for p in group if p.element_type == 2)
        team = out.setdefault(tid, {})
        if xg > 0:
            team["_xg_for"] = xg / games
        if xgc > 0:
            team["_xg_against"] = xgc / games
    return out


def _team_rate(team: dict | None, key: str) -> float | None:
    if not team:
        return None
    raw = team.get(key)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def opponent_expected_goals(
    player_team: dict | None,
    opp_team: dict | None,
    home: bool,
    fixture: dict | None = None,
) -> float:
    """Opponent goals this fixture. Poisson lambda from team xG/xGC, else FDR."""
    own_xgc = _team_rate(player_team, "_xg_against")
    opp_xg = _team_rate(opp_team, "_xg_for")
    venue = HOME_CONCEDE if home else AWAY_CONCEDE
    if own_xgc is not None and opp_xg is not None:
        lam = LEAGUE_GOALS * (opp_xg / LEAGUE_GOALS) * (own_xgc / LEAGUE_GOALS) * venue
    else:
        fdr = _fdr(fixture, home) or 3
        lam = LEAGUE_GOALS * (1.0 + 0.16 * (fdr - 3)) * venue
    return max(0.35, min(3.2, lam))


def clean_sheet_probability(
    player_team: dict | None,
    opp_team: dict | None,
    home: bool,
    fixture: dict | None = None,
) -> float:
    """P(opponent scores 0), from a Poisson on opponent expected goals."""
    return math.exp(-opponent_expected_goals(player_team, opp_team, home, fixture))


def expected_concede_penalty(lam: float) -> float:
    """Expected FPL deduction: −1 for every two goals conceded."""
    total = 0.0
    term = math.exp(-lam)
    for goals in range(0, 12):
        if goals:
            term *= lam / goals
        total += (goals // 2) * term
    return total


def _fixture_cs_mult(
    player_team: dict | None,
    opp_team: dict | None,
    home: bool,
    fixture: dict | None = None,
) -> float:
    own_def = _positive_strength(player_team, "strength_defence_home" if home else "strength_defence_away")
    opp_att = _positive_strength(opp_team, "strength_attack_away" if home else "strength_attack_home")
    fdr_mult = _fdr_mult(_fdr(fixture, home))
    if own_def is None or opp_att is None:
        return fdr_mult
    base = _clamp_mult(own_def / max(opp_att, 0.65), 0.70, 1.45)
    return _clamp_mult(base * fdr_mult, 0.55, 1.60)


def team_matches_played(fixtures: list[dict], team_id: int, before_event: int) -> int:
    events: set[int] = set()
    for fx in fixtures:
        event = fx.get("event")
        if not isinstance(event, int) or event >= before_event:
            continue
        if fx.get("team_h") == team_id or fx.get("team_a") == team_id:
            events.add(event)
    return len(events)


def impute_team_strengths(
    players: list[PlayerView],
    teams: dict[int, dict],
) -> dict[int, dict]:
    """Fill 0 attack/defence strengths from team xG (else the 1–5 overall rating)."""
    out = {tid: dict(team) for tid, team in teams.items()}
    by_team: dict[int, list[PlayerView]] = defaultdict(list)
    for player in players:
        by_team[player.team_id].append(player)

    attack: dict[int, float] = {}
    defence: dict[int, float] = {}
    for tid, group in by_team.items():
        games = max((int(p.team_matches or 0) for p in group), default=0)
        if games < 3:
            most = max((p.minutes for p in group), default=0)
            games = max(int(most / 90), 1)
        xg = sum(p.xg for p in group)
        gks = [p for p in group if p.element_type == 1 and p.xgc > 0]
        xgc = sum(p.xgc for p in gks) if gks else sum(p.xgc for p in group if p.element_type == 2)
        if xg > 0:
            attack[tid] = xg / games
        if xgc > 0:
            defence[tid] = xgc / games

    avg_xg = (sum(attack.values()) / len(attack)) if attack else 1.4
    avg_xgc = (sum(defence.values()) / len(defence)) if defence else 1.4
    for tid, team in out.items():
        if attack_defence_degenerate({tid: team}) is False:
            continue
        att_ratio = (attack[tid] / avg_xg) if tid in attack and avg_xg else None
        def_ratio = (avg_xgc / max(defence[tid], 0.3)) if tid in defence and avg_xgc else None
        if att_ratio is None:
            overall = team.get("strength_overall_home") or team.get("strength_overall_away")
            try:
                if overall and float(overall) > 0:
                    att_ratio = float(overall) / 3.0
            except (TypeError, ValueError):
                att_ratio = None
        if def_ratio is None:
            overall = team.get("strength_overall_home") or team.get("strength_overall_away")
            try:
                if overall and float(overall) > 0:
                    def_ratio = float(overall) / 3.0
            except (TypeError, ValueError):
                def_ratio = None
        if att_ratio is None and def_ratio is None:
            continue
        att_ratio = att_ratio if att_ratio is not None else 1.0
        def_ratio = def_ratio if def_ratio is not None else 1.0
        team["strength_attack_home"] = int(round(att_ratio * 1050))
        team["strength_attack_away"] = int(round(att_ratio * 950))
        team["strength_defence_home"] = int(round(def_ratio * 1050))
        team["strength_defence_away"] = int(round(def_ratio * 950))
    return out


def _p_defcon(defcon90: float, p_play: float, threshold: float) -> float:
    expected = max(0.0, defcon90 * p_play)
    if expected <= 0:
        return 0.0
    cdf = 0.0
    for k in range(int(threshold)):
        cdf += (expected ** k) * math.exp(-expected) / math.factorial(k)
    return min(0.85, max(0.0, 1.0 - cdf))


def _set_piece_pts(player: PlayerView, p_play: float) -> float:
    """Role value on top of shrunk xG/xA. Penalties are already inside xG for
    established takers, so this stays under one expected goal a game."""
    boost = 0.0
    if player.penalties_order == 1:
        boost += 0.45
    elif player.penalties_order == 2:
        boost += 0.12
    if player.direct_freekicks_order == 1:
        boost += 0.18
    elif player.direct_freekicks_order == 2:
        boost += 0.05
    if player.corners_order == 1 and player.element_type in (2, 3):
        boost += 0.10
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
    p_play = playing_probability(player, fixture)
    weight = _profile_weight(player, profile)
    if p_play < 0.05:
        return max(0.0, player.ep_next * p_play * weight)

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
    defcon90 = _rate90(player, "defcon90", "defensive_contribution", PRIOR_DEFCON90[pos])
    saves90 = _rate90(player, "saves90", "saves", 2.5 if pos == 1 else 0.0)

    att_mult = _fixture_attack_mult(player_team, opp_team, home, fixture)
    lam = opponent_expected_goals(player_team, opp_team, home, fixture)

    minutes_pts = 1.7 * p_play
    goal_pts = xg90 * p_play * goal_pts_map[pos] * att_mult
    assist_pts = xa90 * p_play * 3.0 * att_mult
    # Clean sheets and goals conceded follow the fixture, not a flat season rate.
    # Save points stay on the keeper's own rate: scaling them up for a hard
    # fixture is what let a busy underdog keeper outrank a home clean-sheet favourite.
    cs_p = clean_sheet_probability(player_team, opp_team, home, fixture)
    cs_pts = cs_p * p_play * cs_pts_map[pos]
    concede_pts = 0.0
    if pos in (1, 2):
        concede_pts = -expected_concede_penalty(lam) * p_play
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


def gw_xpts(player: PlayerView, index: int = 0) -> float:
    """Expected points for one gameweek in the horizon. Index 0 is the next GW.

    Each entry is the sum of every fixture in that gameweek, so a double counts
    twice and a blank is 0.
    """
    if player.xpts_horizon and 0 <= index < len(player.xpts_horizon):
        return float(player.xpts_horizon[index])
    if index == 0:
        return float(player.xpts)
    return 0.0


def gw1_xpts(player: PlayerView) -> float:
    return gw_xpts(player, 0)


def gw1_captain_score(player: PlayerView) -> float:
    return gw1_xpts(player) * p_start(player)


def score_players(
    players: list[PlayerView],
    fixtures: list[dict],
    next_event: int,
    horizon: int,
    profile: Profile = "balanced",
    teams: dict[int, dict] | None = None,
    warnings: list[str] | None = None,
) -> list[PlayerView]:
    teams = dict(teams or {})
    if attack_defence_degenerate(teams):
        if warnings is not None and STRENGTH_WARNING not in warnings:
            warnings.append(STRENGTH_WARNING)
        for player in players:
            player.team_matches = team_matches_played(fixtures, player.team_id, next_event)
        teams = impute_team_strengths(players, teams)
    else:
        for player in players:
            player.team_matches = team_matches_played(fixtures, player.team_id, next_event)
    teams = attach_goal_rates(players, teams)

    by_team: dict[int, list[dict]] = defaultdict(list)
    team_ids = {p.team_id for p in players}
    for tid in team_ids:
        by_team[tid] = upcoming_fixtures_for_team(fixtures, tid, next_event, horizon)

    events = list(range(next_event, next_event + horizon))
    # A light blend. A heavy ep_next weight on gameweek 1 used to hide the fixture gap.
    ep_blend = 0.05

    for player in players:
        fx_list = by_team[player.team_id]
        weight = _profile_weight(player, profile)
        if not fx_list:
            player.xpts_horizon = [max(0.0, player.ep_next * weight)]
        else:
            by_event: dict[int, float] = defaultdict(float)
            for fixture in fx_list:
                event = fixture.get("event")
                if not isinstance(event, int):
                    continue
                by_event[event] += expected_points_for_fixture(player, fixture, profile, teams)
            # FPL ep_next is one gameweek — blend once, and only if he is likely to play it.
            first_fixture = next((f for f in fx_list if isinstance(f.get("event"), int)), None)
            first_event = first_fixture.get("event") if first_fixture else None
            if isinstance(first_event, int) and playing_probability(player, first_fixture) >= 0.2:
                by_event[first_event] += ep_blend * player.ep_next * weight
            player.xpts_horizon = [by_event.get(event, 0.0) for event in events]
        player.p_start = p_start(player)
        player.xpts = sum(player.xpts_horizon)
    return players
