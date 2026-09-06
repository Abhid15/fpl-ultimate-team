"""FPL season constraints — synced from season_config at startup."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fpl_team_creator.season_config import SeasonConfig

POSITIONS = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}
SQUAD_COUNTS = {1: 2, 2: 5, 3: 5, 4: 3}
XI_MIN = {1: 1, 2: 3, 3: 2, 4: 1}
XI_MAX = {1: 1, 2: 5, 3: 5, 4: 3}
MAX_PER_CLUB = 3
STARTING_BUDGET_TENTHS = 1000
HIT_COST = 4
MAX_BANKED_TRANSFERS = 5
GOAL_POINTS = {1: 10, 2: 6, 3: 5, 4: 4}
CS_POINTS = {1: 4, 2: 4, 3: 1, 4: 0}
CHIP_NAMES = ("wildcard", "freehit", "bboost", "3xc")
H1_CHIP_LAST_GW = 19


def sync_from_config(cfg: SeasonConfig) -> None:
    """Push active SeasonConfig into module-level constants used by the optimizer."""
    global SQUAD_COUNTS, XI_MIN, XI_MAX, MAX_PER_CLUB, STARTING_BUDGET_TENTHS
    global HIT_COST, MAX_BANKED_TRANSFERS, GOAL_POINTS, CS_POINTS, H1_CHIP_LAST_GW
    SQUAD_COUNTS = dict(cfg.squad_counts)
    XI_MIN = dict(cfg.xi_min)
    XI_MAX = dict(cfg.xi_max)
    MAX_PER_CLUB = cfg.max_per_club
    STARTING_BUDGET_TENTHS = cfg.starting_budget_tenths
    HIT_COST = cfg.hit_cost
    MAX_BANKED_TRANSFERS = cfg.max_banked_transfers
    GOAL_POINTS = dict(cfg.goal_points)
    CS_POINTS = dict(cfg.cs_points)
    H1_CHIP_LAST_GW = cfg.chip_half_last_gw


def selling_price(now_cost: int, purchase_cost: int) -> int:
    """FPL selling price in tenths of a million."""
    from fpl_team_creator.season_config import get_config

    if now_cost <= purchase_cost:
        return now_cost
    profit = now_cost - purchase_cost
    fee = get_config().sell_fee_fraction
    return purchase_cost + int(profit * fee)


def inferred_purchase(now_cost: int, cost_change_start: int) -> int:
    return now_cost - cost_change_start


def pounds(tenths: int) -> str:
    return f"£{tenths / 10:.1f}m"
