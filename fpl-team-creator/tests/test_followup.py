"""GW17 follow-up: Poisson clean sheets, one missed start, Bench Boost ties, CLI deps."""

import json
import tomllib
from pathlib import Path
from unittest.mock import patch

from fpl_team_creator.chips import bench_boost_near_tie, format_plan, plan_chips
from fpl_team_creator.cli import main
from fpl_team_creator.model import (
    clean_sheet_probability,
    expected_points_for_fixture,
    p_start,
)
from fpl_team_creator.schema import ChipState, PlayerView
from fpl_team_creator.season_config import SeasonConfig

ROOT = Path(__file__).resolve().parents[1]


def _player(**kwargs) -> PlayerView:
    base = dict(
        id=1,
        web_name="Test",
        full_name="Test Player",
        team_id=1,
        team_short="TST",
        element_type=1,
        now_cost=50,
        cost_change_start=0,
        status="a",
        news="",
        chance_next=100,
        minutes=1350,
        starts=15,
        form=4.0,
        ppg=4.0,
        ep_next=4.0,
        selected_by=10.0,
        xg=0.0,
        xa=0.0,
        xgc=18.0,
        defensive_contribution=0.0,
        saves=60,
        xg90=0.0,
        xa90=0.0,
        xgc90=1.2,
        defcon90=0.0,
        saves90=3.0,
        team_matches=16,
        raw={},
    )
    base.update(kwargs)
    return PlayerView(**base)


def _teams():
    # Spurs defend well and attack. Bournemouth are ordinary. Hull concede, Liverpool attack.
    return {
        1: {"short_name": "TOT", "_xg_for": 1.70, "_xg_against": 0.95},
        2: {"short_name": "BOU", "_xg_for": 1.05, "_xg_against": 1.45},
        3: {"short_name": "HUL", "_xg_for": 0.90, "_xg_against": 1.70},
        4: {"short_name": "LIV", "_xg_for": 1.90, "_xg_against": 1.05},
    }


def test_poisson_clean_sheet_prefers_home_favourite():
    teams = _teams()
    home = {"event": 17, "team_h": 1, "team_a": 2, "team_h_difficulty": 2, "team_a_difficulty": 4}
    away = {"event": 17, "team_h": 1, "team_a": 2, "team_h_difficulty": 2, "team_a_difficulty": 4}
    spurs_cs = clean_sheet_probability(teams[1], teams[2], True, home)
    bou_cs = clean_sheet_probability(teams[2], teams[1], False, away)
    assert spurs_cs > bou_cs + 0.15

    spurs_gk = _player(id=10, web_name="Kinsky", team_id=1, team_short="TOT", saves90=2.6, element_type=1)
    hull_gk = _player(id=11, web_name="Tzolakis", team_id=3, team_short="HUL", saves90=4.4, element_type=1)
    hull_home = {"event": 17, "team_h": 3, "team_a": 4, "team_h_difficulty": 4, "team_a_difficulty": 2}
    # Busy keeper facing Liverpool must not outrank the home clean-sheet favourite.
    assert expected_points_for_fixture(spurs_gk, home, "balanced", teams) > expected_points_for_fixture(
        hull_gk, hull_home, "balanced", teams
    )

    spurs_def = _player(
        id=12, web_name="VanHecke", team_id=1, team_short="TOT", element_type=2,
        xg90=0.08, xa90=0.04, saves90=0.0, defcon90=6.0,
    )
    bou_def = _player(
        id=13, web_name="Silva", team_id=2, team_short="BOU", element_type=2,
        xg90=0.16, xa90=0.06, saves90=0.0, defcon90=6.0,
    )
    bou_away = {"event": 17, "team_h": 1, "team_a": 2, "team_h_difficulty": 2, "team_a_difficulty": 4}
    assert expected_points_for_fixture(spurs_def, home, "balanced", teams) > expected_points_for_fixture(
        bou_def, bou_away, "balanced", teams
    )


def test_one_missed_game_does_not_tank_a_regular_starter():
    regular = _player(starts=15, team_matches=16, minutes=1280, chance_next=100, status="a")
    assert p_start(regular) >= 0.93
    fringe = _player(starts=2, team_matches=14, minutes=230, chance_next=100, status="a", now_cost=55)
    assert p_start(fringe) < 0.30
    assert p_start(regular) > p_start(fringe) + 0.5


def test_bench_boost_near_tie_lists_both_benches():
    weeks = [
        {
            "gameweek": 17,
            "scheduled": True,
            "values": {"bench_boost": 12.4, "triple_captain": 6.0, "free_hit": 0.0},
            "bench": [{"name": "Kinsky", "team": "TOT", "fixture": "H BOU", "xpts": 4.2, "clean_sheet": 0.48}],
        },
        {
            "gameweek": 18,
            "scheduled": True,
            "values": {"bench_boost": 11.9, "triple_captain": 5.5, "free_hit": 0.0},
            "bench": [{"name": "Kinsky", "team": "TOT", "fixture": "A BHA", "xpts": 3.6, "clean_sheet": 0.31}],
        },
    ]
    tie = bench_boost_near_tie(weeks)
    assert tie is not None
    assert tie["weeks"] == [17, 18]
    assert tie["gap"] == 0.5
    text = format_plan(
        {
            "next_gameweek": 17,
            "weeks": [
                {**weeks[0], "blanks": 0, "doubles": 0},
                {**weeks[1], "blanks": 0, "doubles": 0},
            ],
            "plays": [],
            "warnings": [tie["note"]],
            "bench_boost_near_tie": tie,
        }
    )
    assert "near-tie" in text
    assert "GW17 bench" in text and "GW18 bench" in text
    assert "CS 48%" in text and "H BOU" in text

    wide = [
        {"gameweek": 17, "scheduled": True, "values": {"bench_boost": 14.0}},
        {"gameweek": 18, "scheduled": True, "values": {"bench_boost": 10.0}},
    ]
    assert bench_boost_near_tie(wide) is None


def test_plan_chips_near_tie_from_squad_scores():
    squad = []
    pid = 1
    for pos, count in ((1, 2), (2, 5), (3, 5), (4, 3)):
        for _ in range(count):
            squad.append(
                _player(
                    id=pid,
                    web_name=f"P{pid}",
                    element_type=pos,
                    team_id=(pid % 4) + 1,
                    team_short="T",
                    xpts_horizon=[3.0, 3.2],
                    xpts=6.2,
                )
            )
            pid += 1
    fixtures = []
    number = 1
    for gw in (17, 18):
        for home, away in ((1, 2), (3, 4)):
            fixtures.append({"id": number, "event": gw, "finished": False, "team_h": home, "team_a": away})
            number += 1
    plan = plan_chips(
        squad=squad,
        fixtures=fixtures,
        team_ids=[1, 2, 3, 4],
        next_event=17,
        chips=ChipState(),
        horizon=2,
        cfg=SeasonConfig(),
        teams=_teams(),
    )
    assert plan["bench_boost_near_tie"] is not None
    assert "near-tie" in plan["bench_boost_near_tie"]["note"]
    assert plan["bench_boost_near_tie"]["breakdown"]["17"]


def test_jinja2_is_a_declared_runtime_dependency():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = " ".join(project["project"]["dependencies"])
    assert "jinja2" in deps
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "jinja2" in req
    import jinja2  # noqa: F401
    from fpl_team_creator.html_report import render_html  # noqa: F401


def test_chips_cli_does_not_crash_on_catalog(tmp_path, capsys):
    squad = {
        "bank": 10,
        "free_transfers": 1,
        "hits_willing": 0,
        "players": [{"name": f"P{i}", "team": "TOT"} for i in range(15)],
    }
    path = tmp_path / "squad.json"
    path.write_text(json.dumps(squad), encoding="utf-8")
    players = [
        _player(id=i, web_name=f"P{i}", team_id=1, team_short="TOT", element_type=1 if i < 2 else 2)
        for i in range(15)
    ]
    fixtures = [{"id": 1, "event": 18, "finished": False, "team_h": 1, "team_a": 2}]
    teams = {1: {"short_name": "TOT"}, 2: {"short_name": "BOU"}}

    def fake_load(client, horizon, profile, use_overlay=True):
        return players, 18, [], {}, fixtures, teams, [18]

    with patch("fpl_team_creator.cli._init_config"), patch(
        "fpl_team_creator.cli.load_catalog", side_effect=fake_load
    ), patch("fpl_team_creator.cli.resolve_current", return_value=([(p, 45) for p in players], [])):
        code = main(["--quiet-progress", "chips", "--squad", str(path), "--horizon", "1"])
    assert code == 0
    out = capsys.readouterr().out
    assert "Chip plan" in out
    assert "UnboundLocalError" not in out
