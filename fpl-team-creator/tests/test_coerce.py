from pydantic import ValidationError

from fpl_team_creator.coerce import parse_bank, parse_bool, parse_int, parse_mode, parse_name
from fpl_team_creator.schema import ChipState, RecommendRequest, SquadPlayerIn, SquadState


def test_parse_bank_tenths_and_pounds():
    assert parse_bank(8) == 8
    assert parse_bank("8") == 8
    assert parse_bank("£0.8m") == 8
    assert parse_bank(0.8) == 8
    assert parse_bank("1.5") == 15


def test_parse_int_bounds():
    assert parse_int("3", lo=1, hi=8) == 3
    try:
        parse_int(99, lo=1, hi=8)
        assert False
    except ValueError as exc:
        assert "at most 8" in str(exc)


def test_parse_bool_and_mode_aliases():
    assert parse_bool("yes") is True
    assert parse_bool("off") is False
    assert parse_mode("WC") == "wildcard"
    assert parse_mode("fh") == "free_hit"


def test_squad_state_coerces_chatty_json():
    state = SquadState.model_validate(
        {
            "bank": "£0.8m",
            "free_transfers": "1",
            "hits_willing": "0",
            "chips": {"wildcard": "true", "free_hit": "yes", "half": "1"},
            "players": [{"name": " Raya ", "team": "ars"}],
        }
    )
    assert state.bank == 8
    assert state.free_transfers == 1
    assert state.chips.wildcard is True
    assert state.chips.half == "first"
    assert state.players[0].team == "ARS"


def test_player_rejects_empty_name():
    try:
        SquadPlayerIn(name="  ")
        assert False
    except ValidationError:
        pass
    assert parse_name("Salah") == "Salah"


def test_recommend_request_defaults_and_bounds():
    req = RecommendRequest(mode="fresh", horizon="5")
    assert req.horizon == 5
    assert req.profile == "balanced"
    try:
        RecommendRequest(mode="transfers")
        assert False
    except ValidationError:
        pass
    try:
        RecommendRequest(mode="fresh", horizon=99)
        assert False
    except ValidationError:
        pass


def test_chip_state_false_string():
    chips = ChipState.model_validate({"wildcard": "false"})
    assert chips.wildcard is False
