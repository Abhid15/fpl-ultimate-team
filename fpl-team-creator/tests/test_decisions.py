"""Fixture difficulty, minutes, injuries, prices, hits, chips, and config wiring."""

import json
import os
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import httpx

from fpl_team_creator.chips import assign_plays, scan_fixture_weeks
from fpl_team_creator.cli import main
from fpl_team_creator.errors import FplError
from fpl_team_creator.fetch import FplClient
from fpl_team_creator.model import (
    expected_points_for_fixture,
    gw1_xpts,
    p_start,
    playing_probability,
    price_nudge,
    score_players,
)
from fpl_team_creator.optimize import hit_cost, optimize, select_squad
from fpl_team_creator.parse import (
    bank_after_open_transfers,
    chips_for_gameweek,
    infer_free_transfers,
    purchase_costs,
)
from fpl_team_creator.recommend import resolve_horizon
from fpl_team_creator.schema import PlayerView
from fpl_team_creator.season_config import SeasonConfig, init_season_config, reset_config
from mini_bootstrap import mini_bootstrap

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _player(**kwargs) -> PlayerView:
    base = dict(
        id=1,
        web_name="Test",
        full_name="Test Player",
        team_id=1,
        team_short="TST",
        element_type=4,
        now_cost=80,
        cost_change_start=0,
        status="a",
        news="",
        chance_next=100,
        minutes=900,
        starts=10,
        form=5.0,
        ppg=5.0,
        ep_next=6.0,
        selected_by=10.0,
        xg=6.0,
        xa=2.0,
        xgc=0.4,
        defensive_contribution=10.0,
        saves=0,
        xg90=0.6,
        xa90=0.2,
        xgc90=0.1,
        defcon90=2.0,
        saves90=0.0,
        team_matches=10,
        raw={},
    )
    base.update(kwargs)
    return PlayerView(**base)


def _zero_teams():
    blank = {
        "strength_attack_home": 0,
        "strength_attack_away": 0,
        "strength_defence_home": 0,
        "strength_defence_away": 0,
    }
    return {1: dict(blank), 2: dict(blank), 3: dict(blank)}


def _fx(event, opp, fdr, kickoff=None):
    row = {
        "id": event,
        "event": event,
        "finished": False,
        "team_h": 1,
        "team_a": opp,
        "team_h_difficulty": fdr,
        "team_a_difficulty": 6 - fdr,
    }
    if kickoff:
        row["kickoff_time"] = kickoff
    return row


def test_easy_fixture_scores_more_than_hard_when_strengths_are_zero():
    teams = _zero_teams()
    player = _player()
    easy = expected_points_for_fixture(player, _fx(15, 2, 2), "balanced", teams)
    hard = expected_points_for_fixture(player, _fx(16, 3, 5), "balanced", teams)
    assert easy > hard + 0.2


def test_strength_warning_when_api_ratings_are_zero():
    notes: list[str] = []
    player = _player()
    score_players([player], [_fx(15, 2, 2)], 15, 1, "balanced", teams=_zero_teams(), warnings=notes)
    assert any("strengths are 0" in note for note in notes)


def test_rare_starter_has_low_start_probability():
    # 2 starts in 14, plays the full game when he does start.
    rare = _player(minutes=230, starts=2, team_matches=14, chance_next=100, now_cost=55)
    assert p_start(rare) < 0.30
    nailed = _player(minutes=1170, starts=13, team_matches=14, chance_next=100)
    assert p_start(nailed) > 0.8


def test_double_gameweek_sums_both_fixtures_into_gw1():
    teams = {
        i: {
            "strength_attack_home": 1100,
            "strength_attack_away": 1000,
            "strength_defence_home": 1100,
            "strength_defence_away": 1000,
        }
        for i in (1, 2, 3)
    }
    fixtures = [
        _fx(15, 2, 3),
        {"id": 99, "event": 15, "finished": False, "team_h": 3, "team_a": 1, "team_h_difficulty": 3, "team_a_difficulty": 3},
        _fx(16, 2, 3),
    ]
    player = _player(team_matches=14, starts=13, minutes=1170)
    score_players([player], fixtures, 15, 2, "balanced", teams=teams)
    one = expected_points_for_fixture(player, fixtures[0], "balanced", teams)
    two = expected_points_for_fixture(player, fixtures[1], "balanced", teams)
    assert gw1_xpts(player) > one + two - 0.05
    assert player.xpts_horizon[0] > player.xpts_horizon[1]


def test_unknown_return_is_not_a_starter():
    hurt = _player(
        status="i",
        chance_next=0,
        news="Knee injury - Unknown return date",
    )
    assert p_start(hurt) < 0.05
    fit = expected_points_for_fixture(_player(), _fx(15, 2, 3), "balanced", _zero_teams())
    hurt_pts = expected_points_for_fixture(hurt, _fx(15, 2, 3), "balanced", _zero_teams())
    assert hurt_pts < fit * 0.25


def test_expected_back_blanks_only_matches_before_that_date():
    today = date.today()
    back = today + timedelta(days=18)
    news = f"Knee injury - Expected back {back.day} {_MONTHS[back.month - 1]}"
    player = _player(status="i", chance_next=0, news=news, minutes=1000, starts=12, team_matches=14)
    early = _fx(15, 2, 3, kickoff=(today + timedelta(days=2)).isoformat() + "T15:00:00Z")
    late = _fx(17, 2, 3, kickoff=(today + timedelta(days=24)).isoformat() + "T15:00:00Z")
    assert playing_probability(player, early) < 0.05
    assert playing_probability(player, late) > 0.5


def test_primary_penalty_taker_outranks_backup():
    teams = _zero_teams()
    fx = _fx(15, 2, 3)
    none = expected_points_for_fixture(_player(penalties_order=None), fx, "balanced", teams)
    backup = expected_points_for_fixture(_player(penalties_order=2), fx, "balanced", teams)
    first = expected_points_for_fixture(_player(penalties_order=1), fx, "balanced", teams)
    assert first > backup > none


def test_price_nudge_is_a_small_tie_break():
    rising = _player(raw={"price_change_projections": [{"likelihood": 5}]})
    falling = _player(raw={"price_change_projections": [{"likelihood": -5}]})
    assert price_nudge(rising) == 0.4
    assert price_nudge(falling) == -0.4
    assert abs(price_nudge(rising)) < 1.0


def test_free_transfers_bank_up_to_five():
    history = {
        "current": [{"event": i, "event_transfers": 0} for i in range(1, 12)],
        "chips": [],
    }
    free, note = infer_free_transfers(history, next_event=12, max_banked=5)
    assert free == 5
    assert "5" in note
    wildcard = {
        "current": [{"event": 1, "event_transfers": 6}],
        "chips": [{"name": "wildcard", "event": 1}],
    }
    free_wc, _ = infer_free_transfers(wildcard, next_event=2, max_banked=5)
    assert free_wc == 2


def test_purchase_price_and_open_transfers_adjust_bank():
    assert purchase_costs([{"element_in": 5, "element_in_cost": 70, "event": 4, "time": "a"}]) == {5: 70}
    bank, note = bank_after_open_transfers(
        {"last_deadline_bank": 10},
        [{"event": 15, "element_out_cost": 50, "element_in_cost": 60}],
        15,
    )
    assert bank == 0
    assert "GW15" in note


def test_chips_tracked_per_half_and_fh_block():
    early = {"chips": [{"name": "wildcard", "event": 8}]}
    state, _ = chips_for_gameweek(early, 16, half_last_gw=19, half_second_gw=20)
    assert state.half == "first"
    assert state.wildcard is False
    assert state.free_hit is True
    assert state.free_hit_blocked_gws == []
    later = {"chips": [{"name": "freehit", "event": 19}, {"name": "wildcard", "event": 8}]}
    second, note = chips_for_gameweek(later, 20, half_last_gw=19, half_second_gw=20)
    assert second.half == "second"
    assert second.wildcard is True
    assert second.free_hit is True
    assert 20 in second.free_hit_blocked_gws
    assert "GW20" in note


def test_horizon_free_hit_is_one_and_wildcard_is_longer():
    assert resolve_horizon("free_hit", 3)[0] == 1
    assert resolve_horizon("wildcard", 3)[0] == 6
    assert resolve_horizon("transfers", 3)[0] == 3


def test_hit_cost_override_reaches_optimizer(tmp_path):
    reset_config()
    path = tmp_path / "season.json"
    path.write_text(json.dumps({"hit_cost": 6}), encoding="utf-8")
    init_season_config(mini_bootstrap(), path)
    assert hit_cost() == 6
    reset_config()


def test_missing_config_is_an_error(tmp_path):
    reset_config()
    try:
        init_season_config(mini_bootstrap(), tmp_path / "missing.json")
        assert False
    except FplError as exc:
        assert exc.code == "config_missing"
    reset_config()


def test_cli_missing_config_fails_before_api(tmp_path, capsys):
    code = main(["--config", str(tmp_path / "nope.json"), "--quiet-progress", "config"])
    assert code == 1
    err = capsys.readouterr().err
    assert "not found" in err.lower()
    assert "Fix:" in err


def test_scan_finds_blanks_and_doubles():
    team_ids = list(range(1, 21))
    fixtures = []
    number = 1
    full = [(i, i + 1) for i in range(1, 20, 2)]
    for home, away in full:
        fixtures.append({"id": number, "event": 15, "finished": False, "team_h": home, "team_a": away})
        number += 1
    for home, away in full[:5]:
        fixtures.append({"id": number, "event": 16, "finished": False, "team_h": home, "team_a": away})
        number += 1
    for home, away in full:
        fixtures.append({"id": number, "event": 17, "finished": False, "team_h": home, "team_a": away})
        number += 1
    fixtures.append({"id": number, "event": 17, "finished": False, "team_h": 1, "team_a": 20})
    weeks = scan_fixture_weeks(fixtures, team_ids, 15, 3, 38)
    by_gw = {week["gameweek"]: week for week in weeks}
    assert by_gw[15]["blanks"] == 0
    assert by_gw[16]["blanks"] == 10
    assert by_gw[17]["doubles"] >= 2


def test_free_hit_cannot_be_both_sides_of_the_half_boundary():
    cfg = SeasonConfig(chip_half_last_gw=19, chip_half_second_start_gw=20, total_gameweeks=38)
    weeks = []
    for gameweek, fh in ((19, 40.0), (20, 35.0), (21, 6.0)):
        weeks.append(
            {
                "gameweek": gameweek,
                "scheduled": True,
                "blanks": 0,
                "doubles": 0,
                "values": {"bench_boost": 3.0, "triple_captain": 5.0, "free_hit": fh},
            }
        )
    off = {"wildcard": False, "free_hit": True, "bench_boost": True, "triple_captain": True}
    plays = assign_plays(weeks, {"first": dict(off), "second": dict(off)}, cfg, set())
    fh_weeks = [play["gameweek"] for play in plays if play["chip"] == "free_hit"]
    assert 19 in fh_weeks
    assert 20 not in fh_weeks
    assert all(play["gameweek"] <= 19 for play in plays if play["half"] == "first")


def test_get_json_uses_stale_cache_after_retries(tmp_path):
    payload = {"elements": [1]}
    cache = tmp_path / "bootstrap-static.json"
    cache.write_text(json.dumps(payload), encoding="utf-8")
    old = 1_000_000
    os.utime(cache, (old, old))
    request = httpx.Request("GET", "https://fantasy.premierleague.com/api/bootstrap-static/")
    response = httpx.Response(503, request=request)
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value.get.return_value = response
    with patch("fpl_team_creator.fetch.httpx.Client", return_value=mock_cm), patch(
        "fpl_team_creator.fetch.time.sleep"
    ):
        client = FplClient(cache_dir=tmp_path, ttl=10)
        data = client.get_json("/bootstrap-static/", "bootstrap-static")
    assert data == payload
    assert client.warnings


def _owned_squad():
    players = []
    pid = 1
    plan = [(1, 2), (2, 5), (3, 5), (4, 3)]
    for pos, count in plan:
        for _ in range(count):
            players.append(
                PlayerView(
                    id=pid,
                    web_name=f"P{pid}",
                    full_name=f"P{pid}",
                    team_id=(pid % 7) + 1,
                    team_short="T",
                    element_type=pos,
                    now_cost=45,
                    cost_change_start=0,
                    status="a",
                    news="",
                    chance_next=100,
                    minutes=900,
                    starts=10,
                    form=4.0,
                    ppg=4.0,
                    ep_next=4.0,
                    selected_by=10.0,
                    xg=1.0,
                    xa=0.2,
                    xgc=1.0,
                    defensive_contribution=8.0,
                    saves=0,
                    xpts=4.0,
                    xpts_horizon=[4.0],
                    raw={},
                )
            )
            pid += 1
    return players


def test_hits_stay_off_unless_requested_and_then_cost_a_hit():
    owned = _owned_squad()
    star = PlayerView(
        id=99,
        web_name="Star",
        full_name="Star",
        team_id=8,
        team_short="T",
        element_type=4,
        now_cost=45,
        cost_change_start=0,
        status="a",
        news="",
        chance_next=100,
        minutes=900,
        starts=10,
        form=8.0,
        ppg=8.0,
        ep_next=12.0,
        selected_by=20.0,
        xg=4.0,
        xa=1.0,
        xgc=0.2,
        defensive_contribution=4.0,
        saves=0,
        xpts=18.0,
        xpts_horizon=[18.0],
        raw={},
    )
    catalog = owned + [star]
    current = [(player, 45) for player in owned]
    held = optimize(catalog, "transfers", 15, current, 20, 0, 0, None, [15])
    assert held.hits == 0
    assert held.transfers_in == []
    struck = optimize(catalog, "transfers", 15, current, 20, 0, 1, None, [15])
    assert struck.hits == 1
    assert any(player.id == 99 for player in struck.transfers_in)


def test_long_term_absence_is_not_bought():
    owned = _owned_squad()
    ghost = PlayerView(
        id=901,
        web_name="Ghost",
        full_name="Ghost",
        team_id=9,
        team_short="T",
        element_type=4,
        now_cost=40,
        cost_change_start=0,
        status="i",
        news="Knee injury - Unknown return date",
        chance_next=0,
        minutes=0,
        starts=0,
        form=0.0,
        ppg=0.0,
        ep_next=9.0,
        selected_by=5.0,
        xg=0.0,
        xa=0.0,
        xgc=0.0,
        defensive_contribution=0.0,
        saves=0,
        xpts=30.0,
        xpts_horizon=[30.0],
        raw={},
    )
    picked = select_squad(owned + [ghost], budget=1000)
    assert picked is not None
    assert all(player.id != 901 for player in picked)


def test_validate_reads_club_limit_at_call_time(monkeypatch):
    import fpl_team_creator.rules as rules
    from fpl_team_creator.validate import validate_squad

    monkeypatch.setattr(rules, "MAX_PER_CLUB", 1)
    players = _owned_squad()
    # Two goalkeepers share a club once ids wrap; force a pair.
    players[0].team_id = 3
    players[1].team_id = 3
    errors = validate_squad(players)
    assert any("Club 3" in error for error in errors)
