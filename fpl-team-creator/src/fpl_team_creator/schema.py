from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from fpl_team_creator.coerce import (
    BANK_MAX,
    BANK_MIN,
    FT_MAX,
    FT_MIN,
    HITS_MAX,
    HITS_MIN,
    HORIZON_MAX,
    HORIZON_MIN,
    TEAM_ID_MAX,
    TEAM_ID_MIN,
    TRANSFERS_MAX,
    TRANSFERS_MIN,
    parse_bank,
    parse_bool,
    parse_chip_half,
    parse_int,
    parse_mode,
    parse_name,
    parse_profile,
    parse_team,
)

Mode = Literal["fresh", "transfers", "free_hit", "bench_boost", "triple_captain", "wildcard"]
Profile = Literal["conservative", "balanced", "differential"]


class ChipState(BaseModel):
    wildcard: bool = True
    free_hit: bool = True
    bench_boost: bool = True
    triple_captain: bool = True
    half: Literal["first", "second"] = "first"
    # Gameweeks where Free Hit exists but cannot be played (FH19 blocks FH20).
    free_hit_blocked_gws: list[int] = Field(default_factory=list)

    @field_validator("wildcard", "free_hit", "bench_boost", "triple_captain", mode="before")
    @classmethod
    def _bools(cls, value: Any) -> bool:
        return parse_bool(value, default=True)

    @field_validator("half", mode="before")
    @classmethod
    def _half(cls, value: Any) -> str:
        return parse_chip_half(value)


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

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: Any) -> str:
        return parse_name(value)

    @field_validator("team", mode="before")
    @classmethod
    def _team(cls, value: Any) -> str | None:
        return parse_team(value)

    @field_validator("element_id", "purchase_cost", "selling_price", "position_on_pitch", mode="before")
    @classmethod
    def _optional_int(cls, value: Any) -> int | None:
        if value is None or value == "":
            return None
        return parse_int(value, lo=0, hi=10_000)

    @field_validator("is_captain", "is_vice_captain", mode="before")
    @classmethod
    def _flags(cls, value: Any) -> bool:
        return parse_bool(value, default=False)


class SquadState(BaseModel):
    """Current FPL squad as pasted, parsed from a screenshot, or loaded via Team ID."""

    bank: int = Field(description="Remaining budget in tenths of a million, e.g. 15 = £1.5m")
    players: list[SquadPlayerIn] = Field(default_factory=list)
    free_transfers: int = 1
    hits_willing: int = 0
    chips: ChipState = Field(default_factory=ChipState)
    team_id: Optional[int] = None
    notes: Optional[str] = None

    @field_validator("bank", mode="before")
    @classmethod
    def _bank(cls, value: Any) -> int:
        return parse_bank(value)

    @field_validator("free_transfers", mode="before")
    @classmethod
    def _ft(cls, value: Any) -> int:
        return parse_int(value, default=1, lo=FT_MIN, hi=FT_MAX)

    @field_validator("hits_willing", mode="before")
    @classmethod
    def _hits(cls, value: Any) -> int:
        return parse_int(value, default=0, lo=HITS_MIN, hi=HITS_MAX)

    @field_validator("team_id", mode="before")
    @classmethod
    def _team_id(cls, value: Any) -> int | None:
        if value is None or value == "":
            return None
        return parse_int(value, lo=TEAM_ID_MIN, hi=TEAM_ID_MAX)

    @field_validator("players", mode="before")
    @classmethod
    def _players(cls, value: Any) -> Any:
        if value is None:
            return []
        return value

    @model_validator(mode="after")
    def _bank_bounds(self) -> SquadState:
        if self.bank < BANK_MIN or self.bank > BANK_MAX:
            raise ValueError(f"Bank must be between {BANK_MIN} and {BANK_MAX} tenths")
        return self


class RecommendRequest(BaseModel):
    squad: Optional[SquadState] = None
    mode: Mode = "transfers"
    horizon: int = 3
    profile: Profile = "balanced"
    max_transfers: Optional[int] = None

    @field_validator("mode", mode="before")
    @classmethod
    def _mode(cls, value: Any) -> str:
        return parse_mode(value)

    @field_validator("profile", mode="before")
    @classmethod
    def _profile(cls, value: Any) -> str:
        return parse_profile(value)

    @field_validator("horizon", mode="before")
    @classmethod
    def _horizon(cls, value: Any) -> int:
        return parse_int(value, default=3, lo=HORIZON_MIN, hi=HORIZON_MAX)

    @field_validator("max_transfers", mode="before")
    @classmethod
    def _max_transfers(cls, value: Any) -> int | None:
        if value is None or value == "":
            return None
        return parse_int(value, lo=TRANSFERS_MIN, hi=TRANSFERS_MAX)

    @model_validator(mode="after")
    def _squad_for_mode(self) -> RecommendRequest:
        if self.mode != "fresh":
            if self.squad is None:
                raise ValueError(
                    "This mode needs a current 15. Pass a squad JSON, screenshot names, or --team-id."
                )
            if len(self.squad.players) != 15:
                raise ValueError(
                    f"Need exactly 15 players for {self.mode}, got {len(self.squad.players)}."
                )
        return self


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
    team_matches: int = 0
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
