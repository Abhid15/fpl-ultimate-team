from fpl_team_creator.rules import inferred_purchase, selling_price
from fpl_team_creator.schema import PlayerView, SquadPlayerIn
from fpl_team_creator.parse import match_players, normalize_name
from fpl_team_creator.validate import validate_squad, validate_xi


def _player(**kwargs) -> PlayerView:
    defaults = dict(
        id=1,
        web_name="Test",
        full_name="Test Player",
        team_id=1,
        team_short="ARS",
        element_type=3,
        now_cost=80,
        cost_change_start=0,
        status="a",
        news="",
        chance_next=None,
        minutes=270,
        starts=3,
        form=5.0,
        ppg=5.0,
        ep_next=5.0,
        selected_by=10.0,
        xg=1.0,
        xa=0.5,
        xgc=1.0,
        defensive_contribution=12.0,
        saves=0,
        xpts=5.0,
        raw={"second_name": "Player", "first_name": "Test"},
    )
    defaults.update(kwargs)
    return PlayerView(**defaults)


def test_selling_price_half_profit_rounded_down():
    # Bought 100 (£10.0m), now 105 (£10.5m) -> sell 102
    assert selling_price(105, 100) == 102
    # Fallen player sells at now_cost
    assert selling_price(95, 100) == 95
    # No change
    assert selling_price(100, 100) == 100


def test_inferred_purchase_from_cost_change_start():
    assert inferred_purchase(now_cost=105, cost_change_start=5) == 100


def test_normalize_and_match():
    catalog = [
        _player(id=1, web_name="Salah", full_name="Mohamed Salah", team_short="LIV", team_id=14),
        _player(id=2, web_name="Palmer", full_name="Cole Palmer", team_short="CHE", team_id=8),
        _player(id=3, web_name="Palmer", full_name="Cole Palmer II", team_short="BOU", team_id=91),
    ]
    matched, unmatched = match_players(
        [SquadPlayerIn(name="Salah", team="LIV"), SquadPlayerIn(name="Palmer", team="CHE")],
        catalog,
    )
    assert unmatched == []
    assert matched[0][1].id == 1
    assert matched[1][1].id == 2
    assert normalize_name("João Pedro") == "joaopedro"


def test_validate_squad_club_limit():
    players = []
    # 2 GK
    players += [_player(id=i, element_type=1, team_id=1, team_short="A") for i in (1, 2)]
    # 5 DEF from mixed teams
    players += [_player(id=10 + i, element_type=2, team_id=2, team_short="B") for i in range(3)]
    players += [_player(id=20 + i, element_type=2, team_id=3, team_short="C") for i in range(2)]
    # 5 MID — four from team 4 should fail
    players += [_player(id=30 + i, element_type=3, team_id=4, team_short="D") for i in range(4)]
    players += [_player(id=40, element_type=3, team_id=5, team_short="E")]
    # 3 FWD
    players += [_player(id=50 + i, element_type=4, team_id=6, team_short="F") for i in range(3)]
    errors = validate_squad(players)
    assert any("Club 4" in e for e in errors)


def test_validate_xi_min_defenders():
    xi = [_player(id=1, element_type=1)]
    xi += [_player(id=2 + i, element_type=2) for i in range(2)]  # only 2 DEF
    xi += [_player(id=10 + i, element_type=3) for i in range(5)]
    xi += [_player(id=20 + i, element_type=4) for i in range(3)]
    errors = validate_xi(xi)
    assert any("position 2" in e for e in errors)
