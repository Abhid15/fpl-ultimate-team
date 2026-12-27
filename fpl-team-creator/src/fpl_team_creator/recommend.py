from __future__ import annotations

from fpl_team_creator.coerce import parse_int, parse_mode, parse_profile
from fpl_team_creator.errors import FplError
from fpl_team_creator.fetch import FplClient
from fpl_team_creator.model import gw1_xpts, is_long_term_absent, price_nudge, score_players
from fpl_team_creator.optimize import optimize
from fpl_team_creator.overlay import apply_api_football_injuries
from fpl_team_creator.parse import match_players, resolve_selling, squad_from_picks
from fpl_team_creator.rules import POSITIONS, pounds
from fpl_team_creator.season_config import get_config
from fpl_team_creator.report_context import build_fixture_ticker
from fpl_team_creator.schema import PlayerView, RecommendRequest, Recommendation, SquadState
from fpl_team_creator.telemetry import progress, span


def load_catalog(client: FplClient, horizon: int, profile: str, use_overlay: bool = True):
    bootstrap = client.bootstrap()
    fixtures = client.fixtures()
    teams = client.team_map()
    current, nxt = client.current_and_next_event()
    next_event = (nxt or current or {"id": 1})["id"]
    if current and not current.get("finished") and not nxt:
        next_event = current["id"]
    elif nxt:
        next_event = nxt["id"]
    horizon_gws = list(range(next_event, next_event + horizon))
    players = client.players()
    notes = list(getattr(client, "warnings", []) or [])
    if use_overlay:
        notes.extend(apply_api_football_injuries(players))
    score_players(players, fixtures, next_event, horizon, profile, teams=teams, warnings=notes)  # type: ignore[arg-type]
    for note in notes:
        if "strengths are 0" in note:
            progress(note)
            break
    return players, next_event, notes, bootstrap, fixtures, teams, horizon_gws


def resolve_horizon(mode: str, horizon: int) -> tuple[int, str | None]:
    """Free Hit is one gameweek. Wildcard looks further than a normal transfer."""
    if mode == "free_hit":
        if horizon != 1:
            return 1, "Free Hit is optimised for one Gameweek."
        return 1, None
    if mode == "wildcard":
        longer = min(8, max(int(horizon), 6))
        if longer != int(horizon):
            return longer, f"Wildcard horizon set to {longer} Gameweeks."
        return longer, None
    return int(horizon), None


def sanity_notes(rec: Recommendation) -> list[str]:
    """Red flags the chat should not hide: injuries, rotation, price moves."""
    notes: list[str] = []
    seen: set[str] = set()

    def add(text: str) -> None:
        if text not in seen:
            seen.add(text)
            notes.append(text)

    for player in rec.transfers_in:
        if is_long_term_absent(player) or "unknown return" in (player.news or "").lower():
            add(f"{player.web_name} is a long-term injury ({player.news or player.status}).")
        elif player.p_start < 0.35:
            add(f"{player.web_name} has a low start rate ({player.p_start:.0%}).")
        if price_nudge(player) <= -0.2:
            add(f"{player.web_name} is projected to fall in price.")
    for player in rec.xi:
        if player.status in {"i", "d", "s"} and (player.chance_next is None or player.chance_next < 75):
            detail = player.news or player.status
            add(f"{player.web_name} is in the XI but flagged ({detail}).")
        elif player.p_start < 0.4:
            add(f"{player.web_name} is in the XI with a low start rate ({player.p_start:.0%}).")
    for player in rec.transfers_out:
        if price_nudge(player) >= 0.2:
            add(f"{player.web_name} is projected to rise; selling them gives up that price.")
    return notes


def resolve_current(
    squad: SquadState,
    catalog: list[PlayerView],
) -> tuple[list[tuple[PlayerView, int]], list[str]]:
    matched, unmatched = match_players(squad.players, catalog)
    current = [(player, resolve_selling(item, player)) for item, player in matched]
    return current, unmatched


def recommend(req: RecommendRequest, client: FplClient | None = None) -> tuple[Recommendation, list[str]]:
    req = RecommendRequest.model_validate(req) if not isinstance(req, RecommendRequest) else req
    client = client or FplClient()
    horizon, horizon_note = resolve_horizon(req.mode, req.horizon)
    progress("Loading FPL catalog and fixtures")
    with span("recommend", mode=req.mode, horizon=horizon):
        catalog, gw, overlay_notes, _, fixtures, teams, horizon_gws = load_catalog(
            client, horizon, req.profile
        )
        notes = list(overlay_notes)
        if horizon_note:
            notes.append(horizon_note)
        current: list[tuple[PlayerView, int]] = []
        bank = 1000
        ft = req.squad.free_transfers if req.squad else 1
        hits_willing = req.squad.hits_willing if req.squad else 0

        if req.squad:
            bank = req.squad.bank
            current, unmatched = resolve_current(req.squad, catalog)
            if unmatched:
                raise FplError(
                    "Could not match: " + ", ".join(unmatched),
                    code="unmatched_players",
                    hint='Re-run parse-names with club shorts, e.g. --teams "LIV,MCI,ARS".',
                )
            if req.mode != "fresh" and len(current) != 15:
                raise FplError(
                    f"Need 15 matched players for {req.mode}, got {len(current)}.",
                    code="squad_size",
                    hint="Extract all 15 names from the screenshot or squad JSON.",
                )
            chip_note = get_config().chip_expiry_note(gw)
            if chip_note:
                notes.append(chip_note)

        progress("Solving squad")
        rec = optimize(
            catalog=catalog,
            mode=req.mode,
            gameweek=gw,
            current=current if req.mode != "fresh" else current if current else None,
            bank=bank,
            free_transfers=ft,
            hits_willing=hits_willing,
            max_transfers=req.max_transfers,
            horizon_gws=horizon_gws,
        )
        rec.fixture_ticker = build_fixture_ticker(rec.squad, fixtures, teams, horizon_gws)
        rec.notes = notes + rec.notes + sanity_notes(rec)
        return rec, notes


def entry_squad(team_id: int, client: FplClient | None = None) -> tuple[SquadState, list[str]]:
    """Public entry → squad, using history for FT/chips and transfers for buy prices."""
    team_id = parse_int(team_id, lo=1, hi=99_999_999)
    client = client or FplClient()
    current_event, nxt = client.current_and_next_event()
    next_id = (nxt or current_event or {"id": 1})["id"]
    event_id = (current_event or nxt or {"id": 1})["id"]
    entry = client.entry(team_id)
    try:
        picks = client.entry_picks(team_id, event_id)
    except FplError:
        picks = client.entry_picks(team_id, max(1, event_id - 1))
    try:
        history = client.entry_history(team_id)
    except FplError:
        history = None
    try:
        transfers = client.entry_transfers(team_id)
    except FplError:
        transfers = []
    cfg = get_config()
    squad, assumptions = squad_from_picks(
        picks,
        entry,
        client.players(),
        history,
        transfers=transfers,
        next_event=next_id,
        half_last_gw=cfg.chip_half_last_gw,
        half_second_gw=cfg.chip_half_second_start_gw,
    )
    return squad, assumptions


def recommend_from_team_id(
    team_id: int,
    mode: str = "transfers",
    horizon: int | str = 3,
    profile: str = "balanced",
) -> tuple[Recommendation, SquadState, list[str]]:
    mode = parse_mode(mode)
    horizon_n = parse_int(horizon, default=3, lo=1, hi=8)
    profile = parse_profile(profile)
    client = FplClient()
    squad, assumptions = entry_squad(team_id, client)
    req = RecommendRequest(squad=squad, mode=mode, horizon=horizon_n, profile=profile)
    rec, notes = recommend(req, client)
    rec.notes = assumptions + [note for note in rec.notes if note not in assumptions]
    return rec, squad, rec.notes


def _player_clause(player: PlayerView) -> str:
    pos = POSITIONS.get(player.element_type, "?")
    return f"{player.web_name} ({pos}, {player.team_short}, {pounds(player.now_cost)})"


from fpl_team_creator.report_copy import why_join, why_leave
def _mode_sentence(rec: Recommendation) -> str:
    names = {
        "fresh": "This is a from-scratch 15, as if you were filling a new team.",
        "transfers": "This is a normal transfer week: keep most of the squad and only move a few players.",
        "wildcard": "This uses the Wildcard: every transfer is free and the new 15 is permanent.",
        "free_hit": "This uses the Free Hit: the new 15 lasts one Gameweek, then your old squad returns.",
        "bench_boost": "This uses Bench Boost: all 15 players score, so the bench needs to actually play.",
        "triple_captain": "This uses Triple Captain: the captain scores three times, not two.",
    }
    return names.get(rec.mode, f"Mode is {rec.mode}.")


def report_sections(rec: Recommendation) -> list[tuple[str, list[str]]]:
    """Ordered (heading, paragraphs) used by text and HTML reports."""
    by_id = {p.id: p for p in rec.squad + rec.transfers_out}
    cap = by_id.get(rec.captain_id)
    vice = by_id.get(rec.vice_id)
    pos_count = {1: 0, 2: 0, 3: 0, 4: 0}
    for p in rec.xi:
        pos_count[p.element_type] += 1
    formation = f"{pos_count[2]}-{pos_count[3]}-{pos_count[4]}"

    what = [
        _mode_sentence(rec),
        (
            f"Over the modelled horizon the starting eleven plus captain multiplier projects "
            f"{rec.xpts:.1f} points. After these moves you would have about {pounds(rec.bank_after)} "
            f"in the bank. The 15 players list-price at {pounds(rec.squad_cost)}."
        ),
    ]
    if rec.hits:
        hit = get_config().hit_cost
        what.append(
            f"This plan takes {rec.hits} hit(s), which costs {rec.hits * hit} points this Gameweek. "
            "Only confirm the extra transfers if you are happy paying that."
        )
    elif rec.xpts_no_hit is not None:
        what.append(
            f"There is a no-hit alternative at about {rec.xpts_no_hit:.1f} projected points. "
            "Prefer that unless the extra moves clearly pay for a hit."
        )

    outs = (
        [f"Out: {_player_clause(player)}. Why: {why_leave(player)}" for player in rec.transfers_out]
        if rec.transfers_out
        else ["No one needs to leave the squad."]
    )

    if not rec.transfers_in:
        ins = ["No new signings."]
    else:
        ins = []
        paired = list(zip(rec.transfers_out, rec.transfers_in))
        used_in = {b.id for _, b in paired}
        for outgoing, incoming in paired:
            ins.append(
                f"In: {_player_clause(incoming)}, replacing {outgoing.web_name}. "
                f"Why: {why_join(incoming, outgoing)}"
            )
        for player in rec.transfers_in:
            if player.id not in used_in:
                ins.append(f"In: {_player_clause(player)}. Why: {why_join(player, None)}")

    xi_paras = [
        f"Set a {formation} with " + ", ".join(p.web_name for p in rec.xi) + "."
    ]
    if cap:
        xi_paras.append(
            f"Captain {cap.web_name}. Why: highest GW{rec.gameweek} projection in this eleven "
            f"({gw1_xpts(cap):.1f} xPts) among players expected to start."
        )
    if vice:
        xi_paras.append(
            f"Vice-captain {vice.web_name} so the armband still pays if "
            f"{cap.web_name if cap else 'the captain'} blanks."
        )

    bench_paras = []
    if rec.bench:
        names = ", ".join(p.web_name for p in rec.bench)
        bench_paras.append(
            f"Place substitutes in this order, left to right: {names}. "
            "Keep a defender high on the bench if you start with only three defenders, "
            "or an outfield autosub can leave you with an illegal two-defender team."
        )

    chip_advice = {
        "wildcard": "Play the Wildcard with this squad. You cannot play a second chip in the same Gameweek.",
        "freehit": "Play the Free Hit only if this is a blank or a one-week double. The squad reverts afterwards.",
        "bboost": "Play Bench Boost only if all fifteen have a real chance of minutes.",
        "3xc": "Play Triple Captain on the named captain. Do not also play another chip this week.",
    }
    if rec.chip:
        chips = [chip_advice.get(rec.chip, f"Chip in play: {rec.chip}.")]
    else:
        chips = [
            "Do not play a chip unless a later section of the chat says otherwise. "
            "You can only use one chip per Gameweek, and unused first-half chips expire after Gameweek 19."
        ]

    sections: list[tuple[str, list[str]]] = [
        (f"Gameweek {rec.gameweek} recommendation", what),
        ("Players out", outs),
        ("Players in", ins),
        ("Starting eleven", xi_paras),
        ("Bench order", bench_paras or ["No bench listed."]),
        ("Chips", chips),
    ]
    if rec.differentials:
        diffs = ", ".join(f"{p.web_name} ({p.selected_by:.1f}% owned)" for p in rec.differentials)
        sections.append(
            (
                "Lower-ownership picks",
                [f"These players in the 15 are owned by fewer than 8% of managers: {diffs}."],
            )
        )
    user_notes = [
        n
        for n in rec.notes
        if n
        and "API-Football overlay skipped" not in n
        and "First-half chips expire" not in n
        and "Second-half chip set" not in n
    ]
    if user_notes:
        sections.append(
            ("Watch-outs", [n if n.endswith(".") else n + "." for n in user_notes])
        )
    return sections


def format_recommendation(rec: Recommendation) -> str:
    """Human-readable report: full sentences and clear In / Out sections."""
    blocks = []
    for heading, paras in report_sections(rec):
        blocks.append(heading)
        blocks.extend(paras)
        blocks.append("")
    return "\n".join(blocks).strip().replace("\u2212", "-")
