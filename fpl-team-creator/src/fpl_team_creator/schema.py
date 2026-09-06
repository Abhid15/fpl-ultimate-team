from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Mode = Literal["fresh", "transfers", "free_hit", "bench_boost", "triple_captain", "wildcard"]
Profile = Literal["conservative", "balanced", "differential"]


class ChipState(BaseModel):
    wildcard: bool = True
    free_hit: bool = True
    bench_boost: bool = True
    triple_captain: bool = True
    half: Literal["first", "second"] = "first"


class SquadPlayerIn(BaseModel):
    name: str
    team: Optional[str] = None
    element_id: Optional[int] = None
    purchase_cost: Optional[int] = Field(
        default=None, description="Tenths of a million when bought, if known"
    )
    selling_price: Optional[int] = None
    is_captain: bool = False
    is_vice_captain: bool = False
    position_on_pitch: Optional[int] = None


class SquadState(BaseModel):
    """Current FPL squad as pasted, parsed from a screenshot, or loaded via Team ID."""

    bank: int = Field(description="Remaining budget in tenths of a million, e.g. 15 = £1.5m")
    players: list[SquadPlayerIn]
    free_transfers: int = 1
    hits_willing: int = 0
    chips: ChipState = Field(default_factory=ChipState)
    team_id: Optional[int] = None
    notes: Optional[str] = None


class RecommendRequest(BaseModel):
    squad: Optional[SquadState] = None
    mode: Mode = "transfers"
    horizon: int = 3
    profile: Profile = "balanced"
    max_transfers: Optional[int] = None


@dataclass
class PlayerView:
    id: int
    web_name: str
    full_name: str
    team_id: int
    team_short: str
    element_type: int
    now_cost: int
    cost_change_start: int
    status: str
    news: str
    chance_next: Optional[int]
    minutes: int
    starts: int
    form: float
    ppg: float
    ep_next: float
    selected_by: float
    xg: float
    xa: float
    xgc: float
    defensive_contribution: float
    saves: int
    xg90: float = 0.0
    xa90: float = 0.0
    xgc90: float = 0.0
    defcon90: float = 0.0
    saves90: float = 0.0
    penalties_order: int | None = None
    direct_freekicks_order: int | None = None
    corners_order: int | None = None
    p_start: float = 1.0
    xpts: float = 0.0
    xpts_horizon: list[float] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Recommendation:
    mode: str
    gameweek: int
    squad: list[PlayerView]
    xi: list[PlayerView]
    bench: list[PlayerView]
    captain_id: int
    vice_id: int
    transfers_out: list[PlayerView]
    transfers_in: list[PlayerView]
    hits: int
    bank_after: int
    squad_cost: int
    xpts: float
    xpts_no_hit: Optional[float]
    chip: Optional[str]
    notes: list[str]
    differentials: list[PlayerView]
    baseline_xpts: Optional[float] = None
    baseline_hits: int = 0
    captain_shortlist: list[dict[str, Any]] = field(default_factory=list)
    fixture_ticker: list[dict[str, Any]] = field(default_factory=list)
    horizon_gws: list[int] = field(default_factory=list)
