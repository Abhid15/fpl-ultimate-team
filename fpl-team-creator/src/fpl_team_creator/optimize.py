from __future__ import annotations

from collections import Counter, defaultdict

import pulp

from fpl_team_creator.model import gw1_captain_score, gw1_xpts, p_start
from fpl_team_creator.rules import (
    HIT_COST,
    MAX_PER_CLUB,
    SQUAD_COUNTS,
    STARTING_BUDGET_TENTHS,
    XI_MAX,
    XI_MIN,
)
from fpl_team_creator.schema import PlayerView, Recommendation
from fpl_team_creator.validate import validate_squad, validate_xi

TRANSFER_HURDLE = 1.5


def sync_optimizer_from_config(cfg) -> None:
    global TRANSFER_HURDLE
    TRANSFER_HURDLE = cfg.transfer_hurdle


def _solve_binary(prob: pulp.LpProblem) -> bool:
    status = prob.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=20))
    return pulp.LpStatus[status] == "Optimal"


def _squad_objective_score(squad: list[PlayerView], bench_boost: bool = False, triple: bool = False) -> float:
    xi, _ = select_xi(squad, bench_boost=bench_boost)
    cap, _ = pick_captain(xi, triple=triple)
    if bench_boost:
        base = sum(p.xpts for p in squad)
    else:
        base = sum(p.xpts for p in xi)
    if triple:
        return base + 2 * gw1_xpts(cap)
    return base + gw1_xpts(cap)


def select_squad(
    candidates: list[PlayerView],
    budget: int,
    locked: dict[int, int] | None = None,
    max_changes_from: set[int] | None = None,
    max_changes: int | None = None,
    exclude_unavailable: bool = True,
    free_transfers: int = 0,
    penalize_hits: bool = False,
    must_keep: set[int] | None = None,
) -> list[PlayerView] | None:
    """locked maps element_id -> selling_price for currently owned players."""
    locked = locked or {}
    locked_ids = set(locked.keys())
    must_keep = must_keep or set()
    pool = list(candidates)
    if exclude_unavailable:
        filtered = [
            p
            for p in candidates
            if p.id in locked_ids or (p.status != "u" and p.xpts > 0.05)
        ]
        if filtered:
            pool = filtered
    idx = {p.id: p for p in pool}
    x = {p.id: pulp.LpVariable(f"p_{p.id}", cat="Binary") for p in pool}
    prob = pulp.LpProblem("fpl_squad", pulp.LpMaximize)

    changes_out = None
    hits_var = None
    if max_changes_from is not None and max_changes is not None:
        current_in_pool = [pid for pid in max_changes_from if pid in x]
        missing = len(max_changes_from) - len(current_in_pool)
        changes_out = pulp.lpSum(1 - x[pid] for pid in current_in_pool) + missing
        prob += changes_out <= max_changes
        if penalize_hits:
            hits_var = pulp.LpVariable("hits", lowBound=0, cat="Integer")
            prob += hits_var >= changes_out - free_transfers

    obj = pulp.lpSum(x[p.id] * p.xpts for p in pool)
    if penalize_hits and changes_out is not None:
        obj -= TRANSFER_HURDLE * changes_out
        if hits_var is not None:
            obj -= HIT_COST * hits_var
    prob += obj

    for pid in must_keep:
        if pid not in x:
            return None
        prob += x[pid] == 1

    for pos, need in SQUAD_COUNTS.items():
        ids = [p.id for p in pool if p.element_type == pos]
        prob += pulp.lpSum(x[i] for i in ids) == need

    teams = {p.team_id for p in pool}
    for team in teams:
        ids = [p.id for p in pool if p.team_id == team]
        prob += pulp.lpSum(x[i] for i in ids) <= MAX_PER_CLUB

    buy_cost = []
    for p in pool:
        if p.id in locked:
            buy_cost.append(x[p.id] * 0)
        else:
            buy_cost.append(x[p.id] * p.now_cost)
    sold_value = pulp.lpSum((1 - x[pid]) * locked[pid] for pid in locked if pid in x)
    forced_sold = sum(sp for pid, sp in locked.items() if pid not in x)
    prob += pulp.lpSum(buy_cost) <= budget + sold_value + forced_sold

    if not _solve_binary(prob):
        return None
    picked = [idx[pid] for pid, var in x.items() if pulp.value(var) and pulp.value(var) > 0.5]
    return picked


def select_xi(squad: list[PlayerView], bench_boost: bool = False) -> tuple[list[PlayerView], list[PlayerView]]:
    if bench_boost:
        repaired = _xi_ilp(squad)
        if repaired:
            xi = repaired
        else:
            gk = [p for p in squad if p.element_type == 1]
            outfield = [p for p in squad if p.element_type != 1]
            starter_gk = max(gk, key=lambda p: p.xpts)
            xi = [starter_gk] + sorted(outfield, key=lambda p: p.xpts, reverse=True)[:10]
        bench = [p for p in squad if p not in xi]
        return xi, _order_bench(xi, bench)

    xi = _xi_ilp(squad)
    if not xi:
        xi = _xi_greedy(squad)
    bench = [p for p in squad if p.id not in {s.id for s in xi}]
    return xi, _order_bench(xi, bench)


def _xi_ilp(squad: list[PlayerView]) -> list[PlayerView] | None:
    x = {p.id: pulp.LpVariable(f"xi_{p.id}", cat="Binary") for p in squad}
    prob = pulp.LpProblem("fpl_xi", pulp.LpMaximize)
    prob += pulp.lpSum(x[p.id] * p.xpts for p in squad)
    prob += pulp.lpSum(x.values()) == 11
    for pos, mn in XI_MIN.items():
        ids = [p.id for p in squad if p.element_type == pos]
        mx = XI_MAX[pos]
        prob += pulp.lpSum(x[i] for i in ids) >= mn
        prob += pulp.lpSum(x[i] for i in ids) <= mx
    if not _solve_binary(prob):
        return None
    return [p for p in squad if pulp.value(x[p.id]) and pulp.value(x[p.id]) > 0.5]


def _xi_greedy(squad: list[PlayerView]) -> list[PlayerView]:
    by_pos: dict[int, list[PlayerView]] = {1: [], 2: [], 3: [], 4: []}
    for p in sorted(squad, key=lambda q: q.xpts, reverse=True):
        by_pos[p.element_type].append(p)
    xi = [by_pos[1][0]] + by_pos[2][:3] + by_pos[3][:2] + by_pos[4][:1]
    remaining = [p for p in squad if p not in xi]
    remaining.sort(key=lambda p: p.xpts, reverse=True)
    for p in remaining:
        if len(xi) >= 11:
            break
        counts = Counter(q.element_type for q in xi)
        if counts[p.element_type] < XI_MAX[p.element_type]:
            xi.append(p)
    return xi[:11]


def _bench_value(player: PlayerView) -> float:
    return gw1_xpts(player) * p_start(player)


def _order_bench(xi: list[PlayerView], bench: list[PlayerView]) -> list[PlayerView]:
    gk = [p for p in bench if p.element_type == 1]
    out = [p for p in bench if p.element_type != 1]
    out.sort(key=_bench_value, reverse=True)
    def_count = sum(1 for p in xi if p.element_type == 2)
    if def_count <= 3:
        defs = [p for p in out if p.element_type == 2]
        others = [p for p in out if p.element_type != 2]
        out = defs + others
    return gk + out


def pick_captain(xi: list[PlayerView], triple: bool = False) -> tuple[PlayerView, PlayerView]:
    cap = max(xi, key=gw1_captain_score)
    vice_candidates = [p for p in xi if p.id != cap.id]
    vice = max(vice_candidates, key=gw1_captain_score) if vice_candidates else cap
    return cap, vice


def captain_shortlist(xi: list[PlayerView], limit: int = 5) -> list[dict]:
    ranked = sorted(xi, key=gw1_captain_score, reverse=True)[:limit]
    return [
        {
            "name": p.web_name,
            "team": p.team_short,
            "gw1_xpts": round(gw1_xpts(p), 2),
            "p_start": round(p_start(p), 2),
            "captain_score": round(gw1_captain_score(p), 2),
        }
        for p in ranked
    ]


def _maybe_keep_baseline(
    chosen: list[PlayerView] | None,
    current: list[tuple[PlayerView, int]],
    old_ids: set[int],
    free_transfers: int,
) -> list[PlayerView]:
    if not chosen or not current:
        return chosen or [p for p, _ in current]
    baseline = [p for p, _ in current]
    chosen_ids = {p.id for p in chosen}
    if chosen_ids == old_ids:
        return baseline
    n_out = len(old_ids - chosen_ids)
    if n_out == 0:
        return chosen
    hits = max(0, n_out - free_transfers)
    base_score = _squad_objective_score(baseline)
    new_score = _squad_objective_score(chosen)
    hurdle = TRANSFER_HURDLE * min(n_out, free_transfers) + hits * HIT_COST
    if new_score - base_score < hurdle:
        return baseline
    return chosen


def align_transfers_by_position(
    outgoing: list[PlayerView],
    incoming: list[PlayerView],
) -> tuple[list[PlayerView], list[PlayerView]]:
    """Pair OUT→IN like FPL's UI: GK for GK, DEF for DEF, MID for MID, FWD for FWD."""
    outs: dict[int, list[PlayerView]] = defaultdict(list)
    ins: dict[int, list[PlayerView]] = defaultdict(list)
    for player in outgoing:
        outs[player.element_type].append(player)
    for player in incoming:
        ins[player.element_type].append(player)
    for pos in outs:
        outs[pos].sort(key=lambda p: (-p.xpts, p.web_name))
    for pos in ins:
        ins[pos].sort(key=lambda p: (-p.xpts, p.web_name))
    aligned_out: list[PlayerView] = []
    aligned_in: list[PlayerView] = []
    leftovers_out: list[PlayerView] = []
    leftovers_in: list[PlayerView] = []
    for pos in (1, 2, 3, 4):
        o_list = outs.get(pos, [])
        i_list = ins.get(pos, [])
        n = min(len(o_list), len(i_list))
        aligned_out.extend(o_list[:n])
        aligned_in.extend(i_list[:n])
        leftovers_out.extend(o_list[n:])
        leftovers_in.extend(i_list[n:])
    return aligned_out + leftovers_out, aligned_in + leftovers_in


def build_recommendation(
    mode: str,
    gameweek: int,
    new_squad: list[PlayerView],
    old_ids: set[int],
    old_by_id: dict[int, PlayerView],
    bank_before: int,
    locked_prices: dict[int, int],
    free_transfers: int,
    chip: str | None,
    xpts_no_hit: float | None = None,
    baseline_xpts: float | None = None,
    horizon_gws: list[int] | None = None,
) -> Recommendation:
    errors = validate_squad(new_squad)
    if errors:
        raise ValueError("; ".join(errors))
    xi, bench = select_xi(new_squad, bench_boost=chip == "bboost")
    xi_err = validate_xi(xi)
    if xi_err:
        raise ValueError("; ".join(xi_err))
    cap, vice = pick_captain(xi, triple=chip == "3xc")
    new_ids = {p.id for p in new_squad}
    t_out = [old_by_id[i] for i in sorted(old_ids - new_ids) if i in old_by_id]
    t_in = [p for p in new_squad if p.id not in old_ids]
    t_out, t_in = align_transfers_by_position(t_out, t_in)
    n_changes = len(t_out)
    hits = 0 if chip in {"wildcard", "freehit"} or mode in {"fresh", "wildcard", "free_hit"} else max(
        0, n_changes - free_transfers
    )
    spent = sum(p.now_cost for p in t_in)
    proceeds = sum(locked_prices.get(p.id, p.now_cost) for p in t_out)
    bank_after = bank_before + proceeds - spent
    squad_cost = sum(p.now_cost for p in new_squad)
    if chip == "3xc":
        xpts = sum(p.xpts for p in xi) + 2 * gw1_xpts(cap)
    elif chip == "bboost":
        xpts = sum(p.xpts for p in new_squad) + gw1_xpts(cap)
    else:
        xpts = sum(p.xpts for p in xi) + gw1_xpts(cap)
    diffs = sorted(
        [p for p in new_squad if p.selected_by < 8.0],
        key=lambda p: p.xpts,
        reverse=True,
    )[:3]
    notes = []
    if hits:
        notes.append(f"{hits} hit(s) = -{hits * HIT_COST} pts this GW; need ~{hits * HIT_COST + 2:.0f}+ xPts edge.")
    if baseline_xpts is not None and abs(xpts - baseline_xpts) < 0.5 and not t_in:
        notes.append("Holding squad — projected edge is below the transfer hurdle.")
    if errors:
        notes.extend(errors)
    return Recommendation(
        mode=mode,
        gameweek=gameweek,
        squad=sorted(new_squad, key=lambda p: (p.element_type, -p.xpts)),
        xi=xi,
        bench=bench,
        captain_id=cap.id,
        vice_id=vice.id,
        transfers_out=t_out,
        transfers_in=t_in,
        hits=hits,
        bank_after=bank_after,
        squad_cost=squad_cost,
        xpts=xpts,
        xpts_no_hit=xpts_no_hit,
        chip=chip,
        notes=notes,
        differentials=diffs,
        baseline_xpts=baseline_xpts,
        baseline_hits=0,
        captain_shortlist=captain_shortlist(xi),
        fixture_ticker=[],
        horizon_gws=horizon_gws or [],
    )


def optimize(
    catalog: list[PlayerView],
    mode: str,
    gameweek: int,
    current: list[tuple[PlayerView, int]] | None,
    bank: int,
    free_transfers: int,
    hits_willing: int,
    max_transfers: int | None,
    horizon_gws: list[int] | None = None,
) -> Recommendation:
    current = current or []
    locked = {p.id: sell for p, sell in current}
    old_ids = set(locked)
    old_by_id = {p.id: p for p, _ in current}
    horizon_gws = horizon_gws or [gameweek]

    baseline_xpts = None
    if current:
        baseline_xpts = _squad_objective_score([p for p, _ in current])

    if mode in {"fresh", "wildcard"}:
        budget = STARTING_BUDGET_TENTHS if mode == "fresh" and not current else bank
        picked = select_squad(catalog, budget, locked=locked if current else None, exclude_unavailable=True)
        if not picked:
            raise RuntimeError("Could not build a legal squad (CBC infeasible).")
        chip = "wildcard" if mode == "wildcard" else None
        return build_recommendation(
            mode,
            gameweek,
            picked,
            old_ids,
            old_by_id,
            bank,
            locked,
            free_transfers,
            chip,
            baseline_xpts=baseline_xpts,
            horizon_gws=horizon_gws,
        )

    if mode == "free_hit":
        budget = bank
        picked = select_squad(catalog, budget, locked=locked, exclude_unavailable=True)
        if not picked:
            raise RuntimeError("Could not build a Free Hit squad.")
        return build_recommendation(
            mode,
            gameweek,
            picked,
            old_ids,
            old_by_id,
            bank,
            locked,
            free_transfers,
            "freehit",
            baseline_xpts=baseline_xpts,
            horizon_gws=horizon_gws,
        )

    if mode == "triple_captain":
        squad = [p for p, _ in current]
        return build_recommendation(
            mode,
            gameweek,
            squad,
            old_ids,
            old_by_id,
            bank,
            locked,
            free_transfers,
            "3xc",
            baseline_xpts=baseline_xpts,
            horizon_gws=horizon_gws,
        )

    if mode == "bench_boost":
        k = max_transfers if max_transfers is not None else free_transfers + hits_willing
        picked = select_squad(
            catalog,
            bank,
            locked=locked,
            max_changes_from=old_ids,
            max_changes=k,
            free_transfers=free_transfers,
            penalize_hits=True,
        ) or [p for p, _ in current]
        picked = _maybe_keep_baseline(picked, current, old_ids, free_transfers)
        return build_recommendation(
            mode,
            gameweek,
            picked,
            old_ids,
            old_by_id,
            bank,
            locked,
            free_transfers,
            "bboost",
            baseline_xpts=baseline_xpts,
            horizon_gws=horizon_gws,
        )

    k = max_transfers if max_transfers is not None else free_transfers + hits_willing
    no_hit = select_squad(
        catalog,
        bank,
        locked=locked,
        max_changes_from=old_ids,
        max_changes=free_transfers,
        free_transfers=free_transfers,
        penalize_hits=True,
    )
    with_hits = select_squad(
        catalog,
        bank,
        locked=locked,
        max_changes_from=old_ids,
        max_changes=k,
        free_transfers=free_transfers,
        penalize_hits=True,
    )
    chosen = with_hits or no_hit
    chosen = _maybe_keep_baseline(chosen, current, old_ids, free_transfers) if chosen else None
    chosen = chosen or [p for p, _ in current]
    xpts_no_hit = None
    if no_hit:
        xpts_no_hit = _squad_objective_score(no_hit)
    elif current:
        xpts_no_hit = baseline_xpts
    return build_recommendation(
        mode,
        gameweek,
        chosen,
        old_ids,
        old_by_id,
        bank,
        locked,
        free_transfers,
        None,
        xpts_no_hit,
        baseline_xpts=baseline_xpts,
        horizon_gws=horizon_gws,
    )
