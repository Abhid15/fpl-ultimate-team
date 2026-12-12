"""Stable JSON payload for --json / agent parsing."""

from __future__ import annotations

from typing import Any

from fpl_team_creator.rules import pounds
from fpl_team_creator.schema import Recommendation
from fpl_team_creator.season_config import get_config

SCHEMA_VERSION = 1


def recommendation_payload(rec: Recommendation) -> dict[str, Any]:
    cap = next((p.web_name for p in rec.xi if p.id == rec.captain_id), None)
    vice = next((p.web_name for p in rec.xi if p.id == rec.vice_id), None)
    cfg = get_config()
    return {
        "ok": True,
        "schema_version": SCHEMA_VERSION,
        "season": cfg.season_label,
        "gameweek": rec.gameweek,
        "mode": rec.mode,
        "chip": rec.chip,
        "hits": rec.hits,
        "xpts": round(rec.xpts, 2),
        "xpts_no_hit": None if rec.xpts_no_hit is None else round(rec.xpts_no_hit, 2),
        "bank_after": rec.bank_after,
        "bank_after_label": pounds(rec.bank_after),
        "squad_cost": rec.squad_cost,
        "captain_id": rec.captain_id,
        "vice_id": rec.vice_id,
        "captain": cap,
        "vice": vice,
        "xi": [p.web_name for p in rec.xi],
        "bench": [p.web_name for p in rec.bench],
        "transfers_in": [p.web_name for p in rec.transfers_in],
        "transfers_out": [p.web_name for p in rec.transfers_out],
        "horizon_gws": rec.horizon_gws,
        "notes": rec.notes,
    }
