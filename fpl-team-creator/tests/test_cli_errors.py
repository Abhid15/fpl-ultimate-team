from fpl_team_creator.cli import main
from fpl_team_creator.errors import FplError, format_validation_error
from pydantic import ValidationError

from fpl_team_creator.schema import SquadState


def test_cli_parse_names_empty_does_not_need_api(capsys):
    code = main(["--quiet-progress", "parse-names", "--names", " , , "])
    assert code == 1
    err = capsys.readouterr().err
    assert "No player names" in err
    assert "Fix:" in err


def test_cli_invalid_horizon_before_api(capsys):
    code = main(
        [
            "--quiet-progress",
            "recommend",
            "--mode",
            "fresh",
            "--horizon",
            "99",
            "--no-html",
            "--json",
        ]
    )
    assert code == 1
    err = capsys.readouterr().err
    assert "horizon" in err.lower() or "at most" in err.lower() or "Invalid" in err


def test_cli_missing_squad_file(tmp_path, capsys):
    missing = tmp_path / "nope.json"
    code = main(["--quiet-progress", "recommend", "--squad", str(missing), "--no-html"])
    assert code == 1
    assert "not found" in capsys.readouterr().err.lower()


def test_fpl_error_payload():
    err = FplError("boom", code="x", hint="do y")
    body = err.to_dict()
    assert body["ok"] is False
    assert body["schema_version"] == 1
    assert "do y" in err.user_message()


def test_format_validation_error():
    try:
        SquadState.model_validate({"bank": "nope", "players": []})
    except ValidationError as exc:
        text = format_validation_error(exc)
        assert "Invalid input" in text
        assert "bank" in text
    else:
        assert False
