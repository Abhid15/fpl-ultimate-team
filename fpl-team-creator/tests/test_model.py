from fpl_team_creator.model import (
    expected_points_for_fixture,
    gw1_xpts,
    p_start,
    score_players,
    upcoming_fixtures_for_team,
)
from fpl_team_creator.schema import PlayerView


def _player(**kwargs) -> PlayerView:
    base = dict(
        id=1,
        web_name="Test",
        full_name="Test Player",
        team_id=1,
        team_short="TST",
        element_type=3,
        now_cost=80,
        cost_change_start=0,
        status="a",
        news="",
        chance_next=100,
        minutes=270,
        starts=3,
        form=5.0,
        ppg=5.0,
        ep_next=6.0,
        selected_by=10.0,
        xg=2.0,
        xa=1.0,
        xgc=0.5,
        defensive_contribution=20.0,
        saves=0,
        xg90=0.3,
        xa90=0.15,
        xgc90=0.1,
        defcon90=5.0,
        saves90=0.0,
        penalties_order=None,
        direct_freekicks_order=None,
        corners_order=None,
        raw={"code": 12345},
    )
    base.update(kwargs)
    return PlayerView(**base)


def test_upcoming_fixtures_uses_gameweek_window():
    fixtures = [
        {"id": 1, "event": 4, "finished": False, "team_h": 1, "team_a": 2},
        {"id": 2, "event": 4, "finished": False, "team_h": 3, "team_a": 1},
        {"id": 3, "event": 5, "finished": False, "team_h": 1, "team_a": 4},
        {"id": 4, "event": 6, "finished": False, "team_h": 5, "team_a": 1},
        {"id": 5, "event": 7, "finished": False, "team_h": 1, "team_a": 6},
    ]
    result = upcoming_fixtures_for_team(fixtures, 1, 4, 2)
    assert [f["event"] for f in result] == [4, 4, 5]
    assert len(result) == 3


def test_ep_next_blended_once_per_horizon():
    fixtures = [
        {"id": 1, "event": 4, "finished": False, "team_h": 1, "team_a": 2, "team_h_difficulty": 3, "team_a_difficulty": 3},
        {"id": 2, "event": 5, "finished": False, "team_h": 1, "team_a": 3, "team_h_difficulty": 3, "team_a_difficulty": 3},
        {"id": 3, "event": 6, "finished": False, "team_h": 4, "team_a": 1, "team_h_difficulty": 3, "team_a_difficulty": 3},
    ]
    teams = {
        1: {"strength_attack_home": 1100, "strength_attack_away": 1050, "strength_defence_home": 1100, "strength_defence_away": 1050},
        2: {"strength_attack_home": 1000, "strength_attack_away": 1000, "strength_defence_home": 1000, "strength_defence_away": 1000},
        3: {"strength_attack_home": 1000, "strength_attack_away": 1000, "strength_defence_home": 1000, "strength_defence_away": 1000},
        4: {"strength_attack_home": 1000, "strength_attack_away": 1000, "strength_defence_home": 1000, "strength_defence_away": 1000},
    }
    player = _player(ep_next=10.0)
    score_players([player], fixtures, 4, 3, "balanced", teams=teams)
    single = expected_points_for_fixture(player, fixtures[0], "balanced", teams)
    # ep_next (3.5) should appear once, not on every fixture
    assert player.xpts < single * 3 + 10.0


def test_penalty_taker_gets_boost():
    teams = {1: {"strength_attack_home": 1100, "strength_defence_home": 1100, "strength_attack_away": 1050, "strength_defence_away": 1050},
             2: {"strength_attack_home": 1000, "strength_defence_home": 1000, "strength_attack_away": 1000, "strength_defence_away": 1000}}
    fx = {"event": 4, "team_h": 1, "team_a": 2, "team_h_difficulty": 3, "team_a_difficulty": 3}
    base = _player(penalties_order=None)
    pen = _player(penalties_order=1)
    base_pts = expected_points_for_fixture(base, fx, "balanced", teams)
    pen_pts = expected_points_for_fixture(pen, fx, "balanced", teams)
    assert pen_pts > base_pts


def test_gw1_xpts_uses_first_fixture_block():
    player = _player(xpts_horizon=[4.2, 3.1, 2.8])
    assert gw1_xpts(player) == 4.2


def test_new_signing_p_start_not_floor_at_zero():
    rookie = _player(minutes=0, starts=0, now_cost=65)
    assert p_start(rookie) >= 0.30
