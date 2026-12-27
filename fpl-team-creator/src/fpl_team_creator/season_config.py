from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = ROOT / "config" / "season.json"
EXAMPLE_CONFIG_PATH = ROOT / "config" / "season.example.json"

_POS_MAP = {"GKP": 1, "DEF": 2, "MID": 3, "FWD": 4}


@dataclass
class SeasonConfig:
    """Effective FPL season rules — mostly from bootstrap-static, optionally overridden."""

    season_label: str = "current"
    total_gameweeks: int = 38
    chip_half_last_gw: int = 19
    chip_half_second_start_gw: int = 20
    hit_cost: int = 4
    max_banked_transfers: int = 5
    starting_budget_tenths: int = 1000
    max_per_club: int = 3
    sell_fee_fraction: float = 0.5
    squad_counts: dict[int, int] = field(default_factory=lambda: {1: 2, 2: 5, 3: 5, 4: 3})
    xi_min: dict[int, int] = field(default_factory=lambda: {1: 1, 2: 3, 3: 2, 4: 1})
    xi_max: dict[int, int] = field(default_factory=lambda: {1: 1, 2: 5, 3: 5, 4: 3})
    goal_points: dict[int, int] = field(default_factory=lambda: {1: 10, 2: 6, 3: 5, 4: 4})
    cs_points: dict[int, int] = field(default_factory=lambda: {1: 4, 2: 4, 3: 1, 4: 0})
    defcon_enabled: bool = True
    defcon_points: dict[int, int] = field(default_factory=lambda: {2: 2, 3: 2, 4: 2})
    defcon_threshold: dict[int, float] = field(default_factory=lambda: {2: 10.0, 3: 12.0, 4: 12.0})
    transfer_hurdle: float = 1.5
    regression_tau_minutes: float = 450.0
    api_football_season: int | None = None
    source: str = "defaults"
    config_path: str | None = None

    def chip_expiry_note(self, gameweek: int) -> str | None:
        if gameweek <= self.chip_half_last_gw:
            return (
                f"First-half chips expire after GW{self.chip_half_last_gw}. "
                "Unused chips do not roll to the second half."
            )
        return "Second-half chip set — first-half chips are no longer available."

    def to_dict(self) -> dict[str, Any]:
        return {
            "season_label": self.season_label,
            "total_gameweeks": self.total_gameweeks,
            "chip_half_last_gw": self.chip_half_last_gw,
            "chip_half_second_start_gw": self.chip_half_second_start_gw,
            "hit_cost": self.hit_cost,
            "max_banked_transfers": self.max_banked_transfers,
            "starting_budget_tenths": self.starting_budget_tenths,
            "max_per_club": self.max_per_club,
            "sell_fee_fraction": self.sell_fee_fraction,
            "squad_counts": self.squad_counts,
            "goal_points": self.goal_points,
            "cs_points": self.cs_points,
            "defcon_enabled": self.defcon_enabled,
            "defcon_points": self.defcon_points,
            "defcon_threshold": self.defcon_threshold,
            "transfer_hurdle": self.transfer_hurdle,
            "regression_tau_minutes": self.regression_tau_minutes,
            "api_football_season": self.api_football_season,
            "source": self.source,
            "config_path": self.config_path,
        }


_ACTIVE: SeasonConfig | None = None


def get_config() -> SeasonConfig:
    global _ACTIVE
    if _ACTIVE is None:
        _ACTIVE = SeasonConfig()
    return _ACTIVE


def _season_label_from_bootstrap(bootstrap: dict[str, Any]) -> str:
    url = (
        bootstrap.get("game_config", {})
        .get("settings", {})
        .get("static_content_url", "")
    )
    match = re.search(r"/(\d{4})_(\d{2})/?", url)
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    events = bootstrap.get("events") or []
    if events:
        name = events[0].get("name") or ""
        year_match = re.search(r"(\d{4})", name)
        if year_match:
            y = int(year_match.group(1))
            return f"{y}/{str(y + 1)[-2:]}"
    return "current"


def _chip_half_from_bootstrap(bootstrap: dict[str, Any]) -> tuple[int, int]:
    chips = bootstrap.get("chips") or []
    wildcards = [c for c in chips if c.get("name") == "wildcard"]
    if not wildcards:
        return 19, 20
    first = min(wildcards, key=lambda c: c.get("start_event", 1))
    last_gw = int(first.get("stop_event") or 19)
    return last_gw, last_gw + 1


def _scoring_maps(bootstrap: dict[str, Any]) -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
    scoring = bootstrap.get("game_config", {}).get("scoring", {})
    goals = scoring.get("goals_scored", {})
    cs = scoring.get("clean_sheets", {})
    defcon = scoring.get("defensive_contribution", {})
    goal_points = {_POS_MAP[k]: int(v) for k, v in goals.items() if k in _POS_MAP}
    cs_points = {_POS_MAP[k]: int(v) for k, v in cs.items() if k in _POS_MAP}
    defcon_points = {_POS_MAP[k]: int(v) for k, v in defcon.items() if k in _POS_MAP and int(v) > 0}
    return goal_points, cs_points, defcon_points


def from_bootstrap(bootstrap: dict[str, Any]) -> SeasonConfig:
    settings = bootstrap.get("game_settings") or bootstrap.get("game_config", {}).get("rules", {})
    events = bootstrap.get("events") or []
    element_types = bootstrap.get("element_types") or []
    squad_counts = {int(t["id"]): int(t.get("squad_select") or 0) for t in element_types}
    squad_counts = {k: v for k, v in squad_counts.items() if v > 0}
    chip_last, chip_next = _chip_half_from_bootstrap(bootstrap)
    goal_pts, cs_pts, defcon_pts = _scoring_maps(bootstrap)
    max_extra = int(settings.get("max_extra_free_transfers") or 4)
    cfg = SeasonConfig(
        season_label=_season_label_from_bootstrap(bootstrap),
        total_gameweeks=max(int(e.get("id") or 0) for e in events) if events else 38,
        chip_half_last_gw=chip_last,
        chip_half_second_start_gw=chip_next,
        max_banked_transfers=1 + max_extra,
        starting_budget_tenths=int(settings.get("squad_total_spend") or 1000),
        max_per_club=int(settings.get("squad_team_limit") or 3),
        sell_fee_fraction=float(settings.get("transfers_sell_on_fee") or 0.5),
        squad_counts=squad_counts or SeasonConfig().squad_counts,
        goal_points=goal_pts or SeasonConfig().goal_points,
        cs_points=cs_pts or SeasonConfig().cs_points,
        defcon_enabled=bool(defcon_pts),
        defcon_points=defcon_pts or SeasonConfig().defcon_points,
        source="fpl-api",
    )
    year_match = re.match(r"(\d{4})", cfg.season_label.replace("/", ""))
    if year_match:
        cfg.api_football_season = int(year_match.group(1))
    return cfg


def _load_overrides(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else {}


def _apply_overrides(cfg: SeasonConfig, overrides: dict[str, Any], path: Path | None) -> SeasonConfig:
    if not overrides:
        return cfg
    if overrides.get("season_label"):
        cfg.season_label = str(overrides["season_label"])
    if overrides.get("hit_cost") is not None:
        cfg.hit_cost = int(overrides["hit_cost"])
    if overrides.get("transfer_hurdle") is not None:
        cfg.transfer_hurdle = float(overrides["transfer_hurdle"])
    if overrides.get("api_football_season") is not None:
        cfg.api_football_season = int(overrides["api_football_season"])
    defcon = overrides.get("defcon") or {}
    if "enabled" in defcon:
        cfg.defcon_enabled = bool(defcon["enabled"])
    if defcon.get("threshold_def") is not None:
        cfg.defcon_threshold[2] = float(defcon["threshold_def"])
    if defcon.get("threshold_mid_fwd") is not None:
        cfg.defcon_threshold[3] = float(defcon["threshold_mid_fwd"])
        cfg.defcon_threshold[4] = float(defcon["threshold_mid_fwd"])
    opt = overrides.get("optimizer") or {}
    if opt.get("regression_tau_minutes") is not None:
        cfg.regression_tau_minutes = float(opt["regression_tau_minutes"])
    if path:
        cfg.config_path = str(path)
        cfg.source = f"{cfg.source}+override"
    return cfg


def resolve_config_path(path: Path | None = None) -> Path | None:
    if path is not None:
        return path
    env = os.environ.get("FPL_SEASON_CONFIG")
    if env:
        return Path(env)
    if DEFAULT_CONFIG_PATH.exists():
        return DEFAULT_CONFIG_PATH
    return None


def init_season_config(
    bootstrap: dict[str, Any] | None = None,
    config_path: Path | None = None,
) -> SeasonConfig:
    """Load season rules: FPL API bootstrap + optional JSON overrides. Call at CLI startup."""
    global _ACTIVE
    from fpl_team_creator.errors import FplError

    resolved = resolve_config_path(config_path)
    explicit = config_path is not None or bool(os.environ.get("FPL_SEASON_CONFIG"))
    if explicit and resolved is not None and not resolved.exists():
        raise FplError(
            f"Config file not found: {resolved}",
            code="config_missing",
            hint="Pass an existing JSON file to --config, or omit the flag to use the live FPL rules.",
        )
    if bootstrap is not None:
        cfg = from_bootstrap(bootstrap)
    else:
        cfg = SeasonConfig()
    if resolved and resolved.exists():
        cfg = _apply_overrides(cfg, _load_overrides(resolved), resolved)
    _ACTIVE = cfg
    from fpl_team_creator.rules import sync_from_config

    sync_from_config(cfg)
    from fpl_team_creator.optimize import sync_optimizer_from_config

    sync_optimizer_from_config(cfg)
    from fpl_team_creator.model import sync_model_from_config

    sync_model_from_config(cfg)
    return cfg


def reset_config() -> None:
    """For tests."""
    global _ACTIVE
    _ACTIVE = None
