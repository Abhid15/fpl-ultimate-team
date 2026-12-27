from __future__ import annotations

from collections import Counter, defaultdict
from typing import Callable

import pulp

from fpl_team_creator import rules
from fpl_team_creator.model import (
    gw1_captain_score,
    gw1_xpts,
    gw_xpts,
    is_long_term_absent,
    p_start,
    price_nudge,
)
from fpl_team_creator.schema import PlayerView, Recommendation
from fpl_team_creator.validate import validate_squad, validate_xi

TRANSFER_HURDLE = 1.5
# A banked free transfer is worth something: spending it has to beat a real upgrade.
FT_BANK_VALUE = 1.0
GW_DECAY = 0.90
# Bench almost never comes on. GK2 is worth less than the first outfield sub.
BENCH_WEIGHT = {1: 0.05, 2: 0.15, 3: 0.15, 4: 0.15}
ScoreFn = Callable[[PlayerView], float]


def sync_optimizer_from_config(cfg) -> None:
    global TRANSFER_HURDLE
    TRANSFER_HURDLE = cfg.transfer_hurdle


def hit_cost() -> int:
    """Read at call time. Importing HIT_COST freezes the value from startup."""
    return int(rules.HIT_COST)


def _pulp_major() -> int:
    try:
        return int(str(pulp.__version__).split(".", 1)[0])
    except (TypeError, ValueError):
        return 2


def _add_var(prob: pulp.LpProblem, name: str, kind: str = "Binary", low: int | None = None, up: int | None = None):
    """PuLP 2/3 take LpVariable(..., cat=). PuLP 4 only creates variables on the problem."""
    if _pulp_major() >= 4:
        return prob.add_variable(name, lowBound=low, upBound=up, cat=kind)
    kwargs: dict = {"cat": kind}
    if low is not None:
        kwargs["lowBound"] = low
    if up is not None:
        kwargs["upBound"] = up
    return pulp.LpVariable(name, **kwargs)


def _solve_binary(prob: pulp.LpProblem) -> bool:
    if hasattr(pulp, "PULP_CBC_CMD"):
        status = prob.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=25))
        label = pulp.LpStatus[status] if not isinstance(status, str) else status
        return label == "Optimal"
    solver = None
    for factory in (getattr(pulp, "HiGHS", None), getattr(pulp, "COIN_CMD", None)):
        if factory is None:
            continue
        try:
            solver = factory(msg=False, timeLimit=25)
            status = prob.solve(solver)
        except Exception:
            continue
        optimal = getattr(pulp, "LpStatusOptimal", 1)
        if status == optimal or getattr(status, "status", None) == optimal:
            return True
        if str(status).lower().endswith("optimal"):
            return True
    return False


def _gw_scores(player: PlayerView, n_gw: int) -> list[float]:
    if player.xpts_horizon:
        vals = [float(v) for v in player.xpts_horizon[:n_gw]]
        if len(vals) < n_gw:
            vals.extend(0.0 for _ in range(n_gw - len(vals)))
        return vals
    return [float(player.xpts)] + [0.0] * (n_gw - 1)


def _on(var) -> bool:
    value = pulp.value(var)
    return value is not None and value > 0.5


def _squad_objective_score(squad: list[PlayerView], bench_boost: bool = False, triple: bool = False) -> float:
    return project_squad(squad, bench_boost=bench_boost, triple=triple)


def project_squad(squad: list[PlayerView], bench_boost: bool = False, triple: bool = False) -> float:
    """Per-gameweek XI + captain, with the bench down-weighted. Matches the solver."""
    if not squad:
        return 0.0
    n_gw = max((len(p.xpts_horizon) for p in squad if p.xpts_horizon), default=1)
    total = 0.0
    for gw in range(n_gw):
        decay = GW_DECAY ** gw
        score = lambda p, gw=gw: gw_xpts(p, gw)
        xi, bench = select_xi(squad, score_of=score)
        if not xi:
            continue
        cap, _ = pick_captain(xi, score_of=score)
        xi_pts = sum(score(p) for p in xi)
        if bench_boost and gw == 0:
            bench_pts = sum(score(p) for p in bench)
        else:
            bench_pts = sum(BENCH_WEIGHT.get(p.element_type, 0.15) * score(p) for p in bench)
        extra = 2.0 if triple and gw == 0 else 1.0
        total += decay * (xi_pts + bench_pts + extra * score(cap))
    return total


def _shortlist(pool: list[PlayerView], locked_ids: set[int], must_keep: set[int], n_gw: int) -> list[PlayerView]:
    if len(pool) <= 280:
        return pool
    quotas = {1: 28, 2: 80, 3: 80, 4: 50}
    by_pos: dict[int, list[PlayerView]] = defaultdict(list)
    for player in pool:
        by_pos[player.element_type].append(player)
    keep = set(locked_ids) | set(must_keep)
    for pos, group in by_pos.items():
        ranked = sorted(group, key=lambda p: sum(_gw_scores(p, n_gw)), reverse=True)
        cheap = sorted(group, key=lambda p: (p.now_cost, -sum(_gw_scores(p, n_gw))))
        for player in ranked[: quotas.get(pos, 40)]:
            keep.add(player.id)
        for player in cheap[:14]:
            keep.add(player.id)
    return [p for p in pool if p.id in keep]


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
    horizon: int = 1,
    bench_boost: bool = False,
    triple_captain: bool = False,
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
            if p.id in locked_ids or (not is_long_term_absent(p) and p.xpts > 0.05)
        ]
        if filtered:
            pool = filtered
    n_gw = max(1, horizon)
    short = _shortlist(pool, locked_ids, must_keep, n_gw)
    picked = _select_squad_pool(
        short,
        budget,
        locked,
        max_changes_from,
        max_changes,
        free_transfers,
        penalize_hits,
        must_keep,
        n_gw,
        bench_boost,
        triple_captain,
    )
    if picked is None and len(short) != len(pool):
        picked = _select_squad_pool(
            pool,
            budget,
            locked,
            max_changes_from,
            max_changes,
            free_transfers,
            penalize_hits,
            must_keep,
            n_gw,
            bench_boost,
            triple_captain,
        )
    return picked


def _select_squad_pool(
    pool: list[PlayerView],
    budget: int,
    locked: dict[int, int],
    max_changes_from: set[int] | None,
    max_changes: int | None,
    free_transfers: int,
    penalize_hits: bool,
    must_keep: set[int],
    n_gw: int,
    bench_boost: bool,
    triple_captain: bool,
) -> list[PlayerView] | None:
    if not pool:
        return None
    idx = {p.id: p for p in pool}
    prob = pulp.LpProblem("fpl_squad", pulp.LpMaximize)
    x = {p.id: _add_var(prob, f"p_{p.id}", "Binary") for p in pool}
    scores = {p.id: _gw_scores(p, n_gw) for p in pool}

    changes_out = None
    hits_var = None
    free_used = None
    if max_changes_from is not None and max_changes is not None:
        current_in_pool = [pid for pid in max_changes_from if pid in x]
        missing = len(max_changes_from) - len(current_in_pool)
        changes_out = pulp.lpSum(1 - x[pid] for pid in current_in_pool) + missing
        prob += changes_out <= max_changes
        if penalize_hits:
            hits_var = _add_var(prob, "hits", "Integer", low=0)
            free_cap = max(0, min(int(free_transfers), int(rules.MAX_BANKED_TRANSFERS)))
            free_used = _add_var(prob, "free_used", "Integer", low=0, up=free_cap)
            prob += hits_var >= changes_out - free_cap
            prob += hits_var <= changes_out
            prob += free_used <= changes_out
            prob += free_used <= free_cap
            prob += free_used >= changes_out - hits_var

    terms = []
    for gw in range(n_gw):
        decay = GW_DECAY ** gw
        starts = {}
        caps = {}
        for player in pool:
            starts[player.id] = _add_var(prob, f"s_{player.id}_{gw}", "Binary")
            caps[player.id] = _add_var(prob, f"c_{player.id}_{gw}", "Binary")
            prob += starts[player.id] <= x[player.id]
            prob += caps[player.id] <= starts[player.id]
            xp = scores[player.id][gw]
            bench_w = 1.0 if bench_boost and gw == 0 else BENCH_WEIGHT.get(player.element_type, 0.15)
            terms.append(decay * x[player.id] * (bench_w * xp))
            terms.append(decay * starts[player.id] * ((1.0 - bench_w) * xp))
            extra = 2.0 if triple_captain and gw == 0 else 1.0
            terms.append(decay * caps[player.id] * (extra * xp))
        prob += pulp.lpSum(starts.values()) == 11
        prob += pulp.lpSum(caps.values()) == 1
        for pos, mn in rules.XI_MIN.items():
            ids = [p.id for p in pool if p.element_type == pos]
            prob += pulp.lpSum(starts[i] for i in ids) >= mn
            prob += pulp.lpSum(starts[i] for i in ids) <= rules.XI_MAX[pos]

    if penalize_hits and changes_out is not None:
        terms.append(-TRANSFER_HURDLE * changes_out)
        if hits_var is not None:
            # Real hit cost only. Hits are not searched unless the caller allows them.
            terms.append(-hit_cost() * hits_var)
        if free_used is not None:
            bankable = max(0, min(int(free_transfers), int(rules.MAX_BANKED_TRANSFERS)))
            terms.append(FT_BANK_VALUE * (bankable - free_used))
    for player in pool:
        nudge = price_nudge(player)
        if nudge:
            terms.append(x[player.id] * nudge)
    prob += pulp.lpSum(terms) if terms else 0

    for pid in must_keep:
        if pid not in x:
            return None
        prob += x[pid] == 1

    for pos, need in rules.SQUAD_COUNTS.items():
        ids = [p.id for p in pool if p.element_type == pos]
        if len(ids) < need:
            return None
        prob += pulp.lpSum(x[i] for i in ids) == need

    teams = {p.team_id for p in pool}
    for team in teams:
        ids = [p.id for p in pool if p.team_id == team]
        prob += pulp.lpSum(x[i] for i in ids) <= rules.MAX_PER_CLUB

    buy_cost = []
    for player in pool:
        if player.id in locked:
            buy_cost.append(x[player.id] * 0)
        else:
            buy_cost.append(x[player.id] * player.now_cost)
    sold_value = pulp.lpSum((1 - x[pid]) * locked[pid] for pid in locked if pid in x)
    forced_sold = sum(sp for pid, sp in locked.items() if pid not in x)
    prob += pulp.lpSum(buy_cost) <= budget + sold_value + forced_sold

    if not _solve_binary(prob):
        return None
    picked = [idx[pid] for pid, var in x.items() if _on(var)]
    if len(picked) != 15:
        return None
    return picked


def select_xi(
    squad: list[PlayerView],
    bench_boost: bool = False,
    score_of: ScoreFn | None = None,
) -> tuple[list[PlayerView], list[PlayerView]]:
    score_of = score_of or (lambda p: p.xpts)
    if bench_boost:
        repaired = _xi_ilp(squad, score_of)
        if repaired:
            xi = repaired
        else:
            xi = _xi_greedy(squad, score_of)
        bench = [p for p in squad if p not in xi]
        return xi, _order_bench(xi, bench)

    xi = _xi_ilp(squad, score_of)
    if not xi:
        xi = _xi_greedy(squad, score_of)
    bench = [p for p in squad if p.id not in {s.id for s in xi}]
    return xi, _order_bench(xi, bench)


def _xi_ilp(squad: list[PlayerView], score_of: ScoreFn) -> list[PlayerView] | None:
    if len(squad) < 11:
        return None
    prob = pulp.LpProblem("fpl_xi", pulp.LpMaximize)
    x = {p.id: _add_var(prob, f"xi_{p.id}", "Binary") for p in squad}
    prob += pulp.lpSum(x[p.id] * float(score_of(p)) for p in squad)
    prob += pulp.lpSum(x.values()) == 11
    for pos, mn in rules.XI_MIN.items():
        ids = [p.id for p in squad if p.element_type == pos]
        prob += pulp.lpSum(x[i] for i in ids) >= mn
        prob += pulp.lpSum(x[i] for i in ids) <= rules.XI_MAX[pos]
    if not _solve_binary(prob):
        return None
    return [p for p in squad if _on(x[p.id])]


def _xi_greedy(squad: list[PlayerView], score_of: ScoreFn | None = None) -> list[PlayerView]:
    score_of = score_of or (lambda p: p.xpts)
    by_pos: dict[int, list[PlayerView]] = {1: [], 2: [], 3: [], 4: []}
    for player in sorted(squad, key=score_of, reverse=True):
        by_pos[player.element_type].append(player)
    if not by_pos[1]:
        return []
    xi = [by_pos[1][0]] + by_pos[2][:3] + by_pos[3][:2] + by_pos[4][:1]
    remaining = [p for p in squad if p not in xi]
    remaining.sort(key=score_of, reverse=True)
    for player in remaining:
        if len(xi) >= 11:
            break
        counts = Counter(q.element_type for q in xi)
        if counts[player.element_type] < rules.XI_MAX[player.element_type]:
            xi.append(player)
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


def pick_captain(
    xi: list[PlayerView],
    triple: bool = False,
    score_of: ScoreFn | None = None,
) -> tuple[PlayerView, PlayerView]:
    score_of = score_of or gw1_xpts

    def key(player: PlayerView) -> float:
        return float(score_of(player)) * p_start(player)

    cap = max(xi, key=key)
    vice_candidates = [p for p in xi if p.id != cap.id]
    vice = max(vice_candidates, key=key) if vice_candidates else cap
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
    hurdle = TRANSFER_HURDLE * min(n_out, free_transfers) + hits * hit_cost()
    # Keeping the free transfer has a small value of its own.
    if n_out <= free_transfers:
        hurdle += FT_BANK_VALUE * n_out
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
    xi, bench = select_xi(new_squad, bench_boost=chip == "bboost", score_of=gw1_xpts)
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
        cost = hit_cost()
        notes.append(f"{hits} hit(s) = -{hits * cost} pts this GW; need ~{hits * cost + 2:.0f}+ xPts edge.")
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
    free_transfers = max(0, min(int(free_transfers), int(rules.MAX_BANKED_TRANSFERS)))
    horizon_n = 1 if mode == "free_hit" else max(1, len(horizon_gws))

    baseline_xpts = None
    if current:
        baseline_xpts = _squad_objective_score([p for p, _ in current])

    if mode in {"fresh", "wildcard"}:
        budget = rules.STARTING_BUDGET_TENTHS if mode == "fresh" and not current else bank
        picked = select_squad(
            catalog,
            budget,
            locked=locked if current else None,
            exclude_unavailable=True,
            horizon=horizon_n,
        )
        if not picked:
            raise RuntimeError("Could not build a legal squad (solver infeasible).")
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
            horizon_gws=horizon_gws[:horizon_n],
        )

    if mode == "free_hit":
        budget = bank
        picked = select_squad(
            catalog,
            budget,
            locked=locked,
            exclude_unavailable=True,
            horizon=1,
        )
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
            horizon_gws=horizon_gws[:1],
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
        allow_hits = hits_willing > 0 or (
            max_transfers is not None and max_transfers > free_transfers
        )
        k = free_transfers if not allow_hits else (
            max_transfers if max_transfers is not None else free_transfers + hits_willing
        )
        picked = select_squad(
            catalog,
            bank,
            locked=locked,
            max_changes_from=old_ids,
            max_changes=k,
            free_transfers=free_transfers,
            penalize_hits=True,
            horizon=horizon_n,
            bench_boost=True,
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

    # Hits are off unless the squad or CLI asks for them.
    allow_hits = hits_willing > 0 or (
        max_transfers is not None and max_transfers > free_transfers
    )
    k = free_transfers
    if allow_hits:
        k = max_transfers if max_transfers is not None else free_transfers + hits_willing
    no_hit = select_squad(
        catalog,
        bank,
        locked=locked,
        max_changes_from=old_ids,
        max_changes=free_transfers,
        free_transfers=free_transfers,
        penalize_hits=True,
        horizon=horizon_n,
    )
    with_hits = None
    if allow_hits and k > free_transfers:
        with_hits = select_squad(
            catalog,
            bank,
            locked=locked,
            max_changes_from=old_ids,
            max_changes=k,
            free_transfers=free_transfers,
            penalize_hits=True,
            horizon=horizon_n,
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
