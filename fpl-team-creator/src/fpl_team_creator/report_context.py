from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fpl_team_creator.model import gw1_xpts
from fpl_team_creator.report_copy import why_join, why_leave
from fpl_team_creator.rules import POSITIONS, pounds
from fpl_team_creator.schema import PlayerView, Recommendation

PHOTO_BASE = "https://resources.premierleague.com/premierleague/photos/players/250x250/p{code}.png"

MODE_LABELS = {
    "fresh": "Fresh squad",
    "transfers": "Transfers",
    "wildcard": "Wildcard",
    "free_hit": "Free Hit",
    "bench_boost": "Bench Boost",
    "triple_captain": "Triple Captain",
}

CHIP_LABELS = {
    "wildcard": "Wildcard",
    "freehit": "Free Hit",
    "bboost": "Bench Boost",
    "3xc": "Triple Captain",
}


@dataclass
class ReportMeta:
    bank_before: int | None = None
    team_name: str | None = None


def player_photo(player: PlayerView) -> str | None:
    code = player.raw.get("code") if player.raw else None
    if code:
        return PHOTO_BASE.format(code=code)
    return None


def player_dict(
    player: PlayerView,
    *,
    captain: bool = False,
    vice: bool = False,
) -> dict[str, Any]:
    return {
        "id": player.id,
        "name": player.web_name,
        "pos": POSITIONS.get(player.element_type, "?"),
        "element_type": player.element_type,
        "team": player.team_short,
        "price": player.now_cost,
        "price_label": pounds(player.now_cost),
        "xpts": round(player.xpts, 1),
        "xpts_horizon": [round(v, 1) for v in player.xpts_horizon],
        "gw1_xpts": round(gw1_xpts(player), 1),
        "ep_next": round(player.ep_next, 1),
        "selected_by": round(player.selected_by, 1),
        "photo": player_photo(player),
        "captain": captain,
        "vice": vice,
    }


def formation(rec: Recommendation) -> str:
    pos_count = {1: 0, 2: 0, 3: 0, 4: 0}
    for p in rec.xi:
        pos_count[p.element_type] += 1
    return f"{pos_count[2]}-{pos_count[3]}-{pos_count[4]}"


def build_transfer_pairs(rec: Recommendation) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    paired = list(zip(rec.transfers_out, rec.transfers_in))
    used_in = {b.id for _, b in paired}
    for outgoing, incoming in paired:
        pairs.append(_pair_dict(outgoing, incoming))
    for player in rec.transfers_in:
        if player.id not in used_in:
            pairs.append(_pair_dict(None, player))
    return pairs


def _pair_dict(outgoing: PlayerView | None, incoming: PlayerView) -> dict[str, Any]:
    xpts_delta = incoming.xpts - (outgoing.xpts if outgoing else 0.0)
    price_delta = incoming.now_cost - (outgoing.now_cost if outgoing else 0)
    return {
        "out": player_dict(outgoing) if outgoing else None,
        "in": player_dict(incoming),
        "xpts_delta": round(xpts_delta, 1),
        "price_delta": price_delta,
        "price_delta_label": pounds(abs(price_delta)) if price_delta else "£0.0m",
        "why_out": why_leave(outgoing) if outgoing else "",
        "why_in": why_join(incoming, outgoing),
    }


def funds_breakdown(rec: Recommendation, bank_before: int | None) -> dict[str, Any]:
    sales = sum(p.now_cost for p in rec.transfers_out)
    purchases = sum(p.now_cost for p in rec.transfers_in)
    net = sales - purchases
    before = bank_before if bank_before is not None else rec.bank_after - net
    return {
        "sales": sales,
        "sales_label": pounds(sales),
        "purchases": purchases,
        "purchases_label": pounds(purchases),
        "net": net,
        "net_label": pounds(abs(net)) if net else "£0.0m",
        "bank_before": before,
        "bank_before_label": pounds(before),
        "bank_after": rec.bank_after,
        "bank_after_label": pounds(rec.bank_after),
    }


def position_spend(rec: Recommendation) -> dict[str, Any]:
    totals = {"GKP": 0, "DEF": 0, "MID": 0, "FWD": 0}
    for p in rec.squad:
        label = POSITIONS.get(p.element_type, "?")
        if label in totals:
            totals[label] += p.now_cost
    return {
        "labels": list(totals.keys()),
        "values": [v / 10 for v in totals.values()],
    }


def chart_payload(rec: Recommendation, transfer_pairs: list[dict[str, Any]]) -> dict[str, Any]:
    funds = funds_breakdown(rec, None)
    bank = rec.bank_after / 10
    squad_spend = rec.squad_cost / 10
    pos = position_spend(rec)

    out_names: list[str] = []
    out_xpts: list[float] = []
    in_names: list[str] = []
    in_xpts: list[float] = []
    for pair in transfer_pairs:
        if pair["out"]:
            out_names.append(pair["out"]["name"])
            out_xpts.append(pair["out"]["xpts"])
        else:
            out_names.append("-")
            out_xpts.append(0)
        in_names.append(pair["in"]["name"])
        in_xpts.append(pair["in"]["xpts"])

    return {
        "budget": {
            "labels": ["In bank", "Squad spend"],
            "values": [bank, squad_spend],
        },
        "position_spend": pos,
        "xpts_compare": {
            "categories": in_names if in_names else ["No transfers"],
            "out": out_xpts if out_xpts else [0],
            "in": in_xpts if in_xpts else [0],
        },
    }


def build_fixture_ticker(
    squad: list[PlayerView],
    fixtures: list[dict],
    teams: dict[int, dict],
    horizon_gws: list[int],
) -> list[dict[str, Any]]:
    squad_teams = sorted({p.team_id for p in squad})
    rows: list[dict[str, Any]] = []
    for tid in squad_teams:
        team = teams.get(tid, {})
        cells: list[dict[str, Any]] = []
        for gw in horizon_gws:
            gw_fixtures = [
                f
                for f in fixtures
                if f.get("event") == gw
                and not f.get("finished")
                and (f.get("team_h") == tid or f.get("team_a") == tid)
            ]
            if not gw_fixtures:
                cells.append({"gw": gw, "fdr": 0, "labels": ["—"], "dgw": False})
                continue
            labels: list[str] = []
            fdrs: list[int] = []
            for fx in gw_fixtures:
                home = fx.get("team_h") == tid
                fdr = int(fx.get("team_h_difficulty" if home else "team_a_difficulty") or 3)
                opp_id = fx.get("team_a") if home else fx.get("team_h")
                opp = teams.get(opp_id or -1, {})
                labels.append(("H " if home else "A ") + opp.get("short_name", "?"))
                fdrs.append(fdr)
            cells.append(
                {
                    "gw": gw,
                    "fdr": max(fdrs),
                    "labels": labels,
                    "dgw": len(gw_fixtures) > 1,
                }
            )
        rows.append({"team": team.get("short_name", str(tid)), "cells": cells})
    return rows


def filter_watchouts(notes: list[str]) -> list[str]:
    return [
        n if n.endswith(".") else n + "."
        for n in notes
        if n
        and "API-Football overlay skipped" not in n
        and "First-half chips expire" not in n
        and "Second-half chip set" not in n
    ]


def build_report_context(rec: Recommendation, meta: ReportMeta | None = None) -> dict[str, Any]:
    meta = meta or ReportMeta()
    by_id = {p.id: p for p in rec.squad}
    cap = by_id.get(rec.captain_id)
    vice = by_id.get(rec.vice_id)
    transfer_pairs = build_transfer_pairs(rec)
    funds = funds_breakdown(rec, meta.bank_before)
    bank_before = funds["bank_before"]
    bank_delta = rec.bank_after - bank_before

    xi_rows: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: [], 4: []}
    for p in rec.xi:
        xi_rows[p.element_type].append(
            player_dict(
                p,
                captain=p.id == rec.captain_id,
                vice=p.id == rec.vice_id,
            )
        )

    return {
        "gameweek": rec.gameweek,
        "mode": rec.mode,
        "mode_label": MODE_LABELS.get(rec.mode, rec.mode),
        "chip": rec.chip,
        "chip_label": CHIP_LABELS.get(rec.chip, rec.chip) if rec.chip else None,
        "team_name": meta.team_name,
        "formation": formation(rec),
        "kpi": {
            "bank_before": bank_before,
            "bank_before_label": pounds(bank_before),
            "bank_after": rec.bank_after,
            "bank_after_label": pounds(rec.bank_after),
            "bank_delta": bank_delta,
            "bank_delta_label": pounds(abs(bank_delta)) if bank_delta else "£0.0m",
            "squad_cost": rec.squad_cost,
            "squad_cost_label": pounds(rec.squad_cost),
            "xpts": round(rec.xpts, 1),
            "hits": rec.hits,
            "hit_cost": rec.hits * 4,
            "captain_name": cap.web_name if cap else None,
            "captain_xpts": round(gw1_xpts(cap), 1) if cap else None,
            "captain_horizon_xpts": round(cap.xpts, 1) if cap else None,
        },
        "baseline": {
            "xpts": round(rec.baseline_xpts, 1) if rec.baseline_xpts is not None else None,
            "delta": round(rec.xpts - rec.baseline_xpts, 1) if rec.baseline_xpts is not None else None,
        },
        "captain_shortlist": rec.captain_shortlist,
        "fixture_ticker": rec.fixture_ticker,
        "horizon_gws": rec.horizon_gws,
        "funds": funds,
        "transfer_pairs": transfer_pairs,
        "has_transfers": bool(rec.transfers_in or rec.transfers_out),
        "xi_rows": xi_rows,
        "bench": [
            player_dict(p) for p in rec.bench
        ],
        "differentials": [
            {"name": p.web_name, "owned": round(p.selected_by, 1)}
            for p in rec.differentials
        ],
        "watchouts": filter_watchouts(rec.notes),
        "charts": chart_payload(rec, transfer_pairs),
        "xpts_no_hit": round(rec.xpts_no_hit, 1) if rec.xpts_no_hit is not None else None,
    }
