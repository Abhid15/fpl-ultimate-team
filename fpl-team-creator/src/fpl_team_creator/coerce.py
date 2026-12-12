"""Coerce chat/JSON strings into strict types and enforce numeric bounds."""

from __future__ import annotations

from typing import Any

HORIZON_MIN = 1
HORIZON_MAX = 8
BANK_MIN = 0
BANK_MAX = 2000  # tenths of a million
FT_MIN = 0
FT_MAX = 5
HITS_MIN = 0
HITS_MAX = 5
TRANSFERS_MIN = 1
TRANSFERS_MAX = 15
TEAM_ID_MIN = 1
TEAM_ID_MAX = 99_999_999
NAME_MAX = 80

_TRUE = {"1", "true", "yes", "y", "on"}
_FALSE = {"0", "false", "no", "n", "off", ""}

MODE_ALIASES = {
    "wc": "wildcard",
    "wildcard": "wildcard",
    "fh": "free_hit",
    "freehit": "free_hit",
    "free_hit": "free_hit",
    "bb": "bench_boost",
    "benchboost": "bench_boost",
    "bench_boost": "bench_boost",
    "tc": "triple_captain",
    "3xc": "triple_captain",
    "triplecaptain": "triple_captain",
    "triple_captain": "triple_captain",
    "transfers": "transfers",
    "fresh": "fresh",
}

PROFILE_ALIASES = {
    "conservative": "conservative",
    "safe": "conservative",
    "balanced": "balanced",
    "default": "balanced",
    "differential": "differential",
    "diff": "differential",
}


def parse_bool(value: Any, default: bool | None = None) -> bool:
    if value is None:
        if default is None:
            raise ValueError("Expected a boolean")
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        key = value.strip().lower()
        if key in _TRUE:
            return True
        if key in _FALSE:
            return False
    raise ValueError(f"Expected a boolean, got {value!r}")


def parse_int(value: Any, *, default: int | None = None, lo: int | None = None, hi: int | None = None) -> int:
    if value is None or value == "":
        if default is None:
            raise ValueError("Expected an integer")
        n = default
    elif isinstance(value, bool):
        raise ValueError("Expected an integer, not a boolean")
    elif isinstance(value, int):
        n = value
    elif isinstance(value, float) and value.is_integer():
        n = int(value)
    elif isinstance(value, str):
        text = value.strip().replace(",", "")
        if text == "":
            if default is None:
                raise ValueError("Expected an integer")
            n = default
        else:
            try:
                n = int(text, 10)
            except ValueError as exc:
                try:
                    f = float(text)
                except ValueError:
                    raise ValueError(f"Expected an integer, got {value!r}") from exc
                if not f.is_integer():
                    raise ValueError(f"Expected an integer, got {value!r}") from exc
                n = int(f)
    else:
        raise ValueError(f"Expected an integer, got {value!r}")
    if lo is not None and n < lo:
        raise ValueError(f"Must be at least {lo}, got {n}")
    if hi is not None and n > hi:
        raise ValueError(f"Must be at most {hi}, got {n}")
    return n


def parse_bank(value: Any, default: int | None = None) -> int:
    """Bank in tenths of a million. Accepts 8, '8', 0.8, '£0.8m'."""
    if value is None or value == "":
        if default is None:
            raise ValueError("Bank is required (tenths of a million; 8 = £0.8m)")
        return parse_int(default, lo=BANK_MIN, hi=BANK_MAX)
    if isinstance(value, bool):
        raise ValueError("Bank must be a number")
    if isinstance(value, int):
        return parse_int(value, lo=BANK_MIN, hi=BANK_MAX)
    if isinstance(value, float):
        tenths = int(round(value * 10)) if (not value.is_integer() and abs(value) < 30) else int(round(value))
        return parse_int(tenths, lo=BANK_MIN, hi=BANK_MAX)
    if isinstance(value, str):
        raw = value.strip()
        if raw == "":
            return parse_bank(None, default)
        text = raw.lower().replace(",", "")
        has_unit = "£" in raw or text.endswith("m") or "million" in text
        numeric = text.replace("£", "").replace("million", "").replace("m", "").strip()
        try:
            amount = float(numeric)
        except ValueError as exc:
            raise ValueError(f"Bank must be a number, got {value!r}") from exc
        if has_unit or ("." in numeric and abs(amount) < 30):
            tenths = int(round(amount * 10))
        else:
            tenths = int(round(amount))
        return parse_int(tenths, lo=BANK_MIN, hi=BANK_MAX)
    raise ValueError(f"Bank must be a number, got {value!r}")


def parse_mode(value: Any, default: str = "transfers") -> str:
    if value is None or value == "":
        return default
    key = str(value).strip().lower().replace(" ", "_").replace("-", "_")
    if key in MODE_ALIASES:
        return MODE_ALIASES[key]
    raise ValueError(
        f"Unknown mode {value!r}. Use transfers, wildcard, free_hit, bench_boost, triple_captain, or fresh."
    )


def parse_profile(value: Any, default: str = "balanced") -> str:
    if value is None or value == "":
        return default
    key = str(value).strip().lower().replace(" ", "_").replace("-", "_")
    if key in PROFILE_ALIASES:
        return PROFILE_ALIASES[key]
    raise ValueError(f"Unknown profile {value!r}. Use conservative, balanced, or differential.")


def parse_chip_half(value: Any, default: str = "first") -> str:
    if value is None or value == "":
        return default
    key = str(value).strip().lower().replace(" ", "_")
    if key in {"first", "1", "first_half", "h1"}:
        return "first"
    if key in {"second", "2", "second_half", "h2"}:
        return "second"
    raise ValueError("Chip half must be 'first' or 'second'")


def parse_name(value: Any) -> str:
    if value is None:
        raise ValueError("Player name is required")
    name = str(value).strip()
    if not name:
        raise ValueError("Player name cannot be empty")
    if len(name) > NAME_MAX:
        raise ValueError(f"Player name is too long (max {NAME_MAX} characters)")
    return name


def parse_team(value: Any) -> str | None:
    if value is None:
        return None
    team = str(value).strip().upper()
    return team or None
