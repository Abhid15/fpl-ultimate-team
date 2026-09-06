"""2026/27 FPL constraints used by the validator and optimizer."""

from __future__ import annotations

POSITIONS = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}
SQUAD_COUNTS = {1: 2, 2: 5, 3: 5, 4: 3}
XI_MIN = {1: 1, 2: 3, 3: 2, 4: 1}
XI_MAX = {1: 1, 2: 5, 3: 5, 4: 3}
MAX_PER_CLUB = 3
STARTING_BUDGET_TENTHS = 1000  # £100.0m
HIT_COST = 4
MAX_BANKED_TRANSFERS = 5
GOAL_POINTS = {1: 10, 2: 6, 3: 5, 4: 4}
CS_POINTS = {1: 4, 2: 4, 3: 1, 4: 0}
CHIP_NAMES = ("wildcard", "freehit", "bboost", "3xc")
H1_CHIP_LAST_GW = 19


def selling_price(now_cost: int, purchase_cost: int) -> int:
    """FPL selling price in tenths of a million."""
    if now_cost <= purchase_cost:
        return now_cost
    profit = now_cost - purchase_cost
    return purchase_cost + profit // 2


def inferred_purchase(now_cost: int, cost_change_start: int) -> int:
    return now_cost - cost_change_start


def pounds(tenths: int) -> str:
    return f"£{tenths / 10:.1f}m"
