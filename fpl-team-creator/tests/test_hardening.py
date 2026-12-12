from unittest.mock import MagicMock, patch

import httpx

from fpl_team_creator.errors import FplError
from fpl_team_creator.fetch import FplClient
from fpl_team_creator.output import recommendation_payload
from fpl_team_creator.parse import match_players
from fpl_team_creator.schema import PlayerView, Recommendation, SquadPlayerIn
from fpl_team_creator.validate import validate_squad, validate_xi


def test_get_json_404_is_user_error(tmp_path):
    request = httpx.Request("GET", "https://fantasy.premierleague.com/api/entry/1/")
    response = httpx.Response(404, request=request)
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value.get.return_value = response
    with patch("fpl_team_creator.fetch.httpx.Client", return_value=mock_cm):
        client = FplClient(cache_dir=tmp_path, ttl=60)
        try:
            client.get_json("/entry/1/", None)
            assert False
        except FplError as exc:
            assert exc.code == "api_not_found"
            assert exc.hint


def test_validate_none_and_empty():
    errs = validate_squad(None)
    assert any("15" in e for e in errs)
    assert validate_xi([]) != []


def test_match_players_empty_catalog():
    matched, unmatched = match_players([SquadPlayerIn(name="Salah")], [])
    assert matched == []
    assert unmatched == ["Salah"]


def test_match_players_large_catalog():
    catalog = []
    for i in range(1, 801):
        catalog.append(
            PlayerView(
                id=i,
                web_name="Salah" if i == 1 else f"P{i}",
                full_name="Mohamed Salah" if i == 1 else f"Player {i}",
                team_id=(i % 20) + 1,
                team_short="LIV" if i == 1 else "T",
                element_type=1,
                now_cost=45,
                cost_change_start=0,
                status="a",
                news="",
                chance_next=100,
                minutes=0,
                starts=0,
                form=0.0,
                ppg=0.0,
                ep_next=0.0,
                selected_by=0.0,
                xg=0.0,
                xa=0.0,
                xgc=0.0,
                defensive_contribution=0.0,
                saves=0,
                raw={"first_name": "Mohamed" if i == 1 else "P", "second_name": "Salah" if i == 1 else str(i)},
            )
        )
    matched, unmatched = match_players(
        [SquadPlayerIn(name="Salah"), SquadPlayerIn(name="DefinitelyNobody")],
        catalog,
    )
    assert len(matched) == 1
    assert unmatched == ["DefinitelyNobody"]


def test_recommendation_payload_schema():
    player = PlayerView(
        id=1,
        web_name="Raya",
        full_name="Raya",
        team_id=1,
        team_short="ARS",
        element_type=1,
        now_cost=55,
        cost_change_start=0,
        status="a",
        news="",
        chance_next=100,
        minutes=90,
        starts=1,
        form=1.0,
        ppg=1.0,
        ep_next=1.0,
        selected_by=1.0,
        xg=0.0,
        xa=0.0,
        xgc=0.0,
        defensive_contribution=0.0,
        saves=0,
        raw={},
    )
    rec = Recommendation(
        mode="transfers",
        gameweek=5,
        squad=[player],
        xi=[player],
        bench=[],
        captain_id=1,
        vice_id=1,
        transfers_out=[],
        transfers_in=[],
        hits=0,
        bank_after=8,
        squad_cost=990,
        xpts=10.0,
        xpts_no_hit=10.0,
        chip=None,
        notes=[],
        differentials=[],
    )
    payload = recommendation_payload(rec)
    assert payload["ok"] is True
    assert payload["schema_version"] == 1
    assert payload["captain"] == "Raya"
    assert payload["xi"] == ["Raya"]
    assert "bank_after_label" in payload
