import json
from pathlib import Path

from fpl_team_creator.season_config import from_bootstrap, init_season_config, reset_config


def _bootstrap_fixture() -> dict:
    return json.loads(
        Path(__file__).resolve().parents[1].joinpath("data/cache/bootstrap-static.json").read_text(
            encoding="utf-8"
        )
    )


def test_from_bootstrap_reads_season_and_chips():
    bootstrap = _bootstrap_fixture()
    cfg = from_bootstrap(bootstrap)
    assert cfg.season_label in {"2026/27", "current"}
    assert cfg.chip_half_last_gw == 19
    assert cfg.total_gameweeks == 38
    assert cfg.max_per_club == 3
    assert cfg.starting_budget_tenths == 1000
    assert cfg.defcon_enabled is True
    assert cfg.goal_points[4] == 4


def test_init_with_override_file(tmp_path):
    reset_config()
    override = tmp_path / "season.json"
    override.write_text(
        json.dumps({"transfer_hurdle": 2.5, "defcon": {"enabled": False}}),
        encoding="utf-8",
    )
    init_season_config(_bootstrap_fixture(), override)
    from fpl_team_creator.season_config import get_config
    from fpl_team_creator.optimize import TRANSFER_HURDLE

    cfg = get_config()
    assert cfg.transfer_hurdle == 2.5
    assert cfg.defcon_enabled is False
    assert TRANSFER_HURDLE == 2.5
    reset_config()


def test_selling_price_uses_config_fee():
    reset_config()
    init_season_config(_bootstrap_fixture())
    from fpl_team_creator.rules import selling_price

    assert selling_price(100, 80) == 90
    reset_config()
