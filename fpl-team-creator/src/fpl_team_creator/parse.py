from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

from fpl_team_creator.rules import inferred_purchase, selling_price
from fpl_team_creator.schema import ChipState, PlayerView, SquadPlayerIn, SquadState

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_name(name: str) -> str:
    stripped = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return _NON_ALNUM.sub("", stripped.lower())


def _aliases(player: PlayerView) -> set[str]:
    parts = {
        player.web_name,
        player.full_name,
        str(player.raw.get("second_name") or ""),
        str(player.raw.get("first_name") or ""),
    }
    return {normalize_name(p) for p in parts if p}


def match_players(
    names: list[SquadPlayerIn],
    catalog: list[PlayerView],
) -> tuple[list[tuple[SquadPlayerIn, PlayerView]], list[str]]:
    by_norm: dict[str, list[PlayerView]] = defaultdict(list)
    for player in catalog:
        for alias in _aliases(player):
            by_norm[alias].append(player)

    matched: list[tuple[SquadPlayerIn, PlayerView]] = []
    unmatched: list[str] = []
    used: set[int] = set()

    for item in names:
        picked = _match_one(item, catalog, by_norm, used)
        if picked is None:
            unmatched.append(item.name)
        else:
            matched.append((item, picked))
            used.add(picked.id)
    return matched, unmatched


def _match_one(
    item: SquadPlayerIn,
    catalog: list[PlayerView],
    by_norm: dict[str, list[PlayerView]],
    used: set[int],
) -> PlayerView | None:
    if item.element_id:
        found = next((p for p in catalog if p.id == item.element_id and p.id not in used), None)
        if found:
            return found

    key = normalize_name(item.name)
    team_key = normalize_name(item.team) if item.team else ""

    def team_ok(player: PlayerView) -> bool:
        if not team_key:
            return True
        return team_key in {
            normalize_name(player.team_short),
            normalize_name(str(player.team_id)),
        }

    cands = [p for p in by_norm.get(key, []) if p.id not in used and team_ok(p)]
    if not cands:
        cands = [
            p
            for p in catalog
            if p.id not in used
            and team_ok(p)
            and (key in normalize_name(p.web_name) or key in normalize_name(p.full_name))
        ]
    if len(cands) == 1:
        return cands[0]
    exact = [p for p in cands if normalize_name(p.web_name) == key]
    if len(exact) == 1:
        return exact[0]
    if len(cands) > 1 and not team_key:
        return None
    if len(exact) > 1:
        return None
    return cands[0] if len(cands) == 1 else None


def resolve_selling(item: SquadPlayerIn, player: PlayerView) -> int:
    if item.selling_price is not None:
        return item.selling_price
    purchase = item.purchase_cost
    if purchase is None:
        purchase = inferred_purchase(player.now_cost, player.cost_change_start)
    return selling_price(player.now_cost, purchase)


def infer_free_transfers(
    history: dict | None,
    next_event: int,
    max_banked: int = 5,
) -> tuple[int, str]:
    """FT for the upcoming gameweek from public history. Caps at the season bank limit."""
    rows = (history or {}).get("current") or []
    if not rows:
        return 1, "Free transfers assumed to be 1 (public history had no gameweeks)."
    chip_events: dict[int, set[str]] = {}
    for chip in (history or {}).get("chips") or []:
        chip_events.setdefault(int(chip.get("event") or 0), set()).add(str(chip.get("name") or ""))
    free = 1
    for row in sorted(rows, key=lambda item: int(item.get("event") or 0)):
        event = int(row.get("event") or 0)
        if event >= next_event:
            break
        names = chip_events.get(event, set())
        if "wildcard" in names or "freehit" in names:
            made = 0
        else:
            made = int(row.get("event_transfers") or 0)
        free = min(max_banked, max(0, free - made) + 1)
    free = max(0, min(max_banked, free))
    return free, f"Free transfers inferred as {free} from public entry history (banked up to {max_banked})."


def purchase_costs(transfers: list[dict] | None) -> dict[int, int]:
    """Last buy price per element from /entry/{id}/transfers/."""
    costs: dict[int, int] = {}
    ordered = sorted(
        transfers or [],
        key=lambda item: (int(item.get("event") or 0), str(item.get("time") or "")),
    )
    for transfer in ordered:
        element = transfer.get("element_in")
        cost = transfer.get("element_in_cost")
        if element is None or cost is None:
            continue
        costs[int(element)] = int(cost)
    return costs


def bank_after_open_transfers(
    entry_payload: dict,
    transfers: list[dict] | None,
    next_event: int,
) -> tuple[int, str]:
    bank = int(entry_payload.get("last_deadline_bank") or 0)
    delta = 0
    count = 0
    for transfer in transfers or []:
        if int(transfer.get("event") or 0) != next_event:
            continue
        delta += int(transfer.get("element_out_cost") or 0) - int(transfer.get("element_in_cost") or 0)
        count += 1
    if count:
        return bank + delta, f"Bank adjusted for {count} transfer(s) already made for GW{next_event}."
    return bank, "Bank is the last deadline bank."


def chips_for_gameweek(
    history: dict | None,
    gameweek: int,
    *,
    half_last_gw: int = 19,
    half_second_gw: int = 20,
) -> tuple[ChipState, str]:
    """Chips still available in the current half. A FH in the last H1 week blocks H2 week 1."""
    plays = (history or {}).get("chips") or []
    half = "first" if gameweek <= half_last_gw else "second"
    if half == "first":
        relevant = [chip for chip in plays if int(chip.get("event") or 0) <= half_last_gw]
    else:
        relevant = [chip for chip in plays if int(chip.get("event") or 0) >= half_second_gw]
    used = {str(chip.get("name") or "") for chip in relevant}
    fh_events = {int(chip.get("event") or 0) for chip in plays if chip.get("name") == "freehit"}
    blocked: list[int] = []
    if half_last_gw in fh_events:
        blocked.append(half_second_gw)
    state = ChipState(
        wildcard="wildcard" not in used,
        free_hit="freehit" not in used,
        bench_boost="bboost" not in used,
        triple_captain="3xc" not in used,
        half=half,
        free_hit_blocked_gws=blocked,
    )
    used_label = ", ".join(sorted(name for name in used if name)) or "none"
    note = f"Chips for the {half} half from public history; already used: {used_label}."
    if blocked:
        note += f" Free Hit cannot be played in GW{blocked[0]}."
    return state, note


def squad_from_picks(
    picks_payload: dict,
    entry_payload: dict,
    catalog: list[PlayerView],
    history_payload: dict | None = None,
    transfers: list[dict] | None = None,
    next_event: int | None = None,
    half_last_gw: int = 19,
    half_second_gw: int = 20,
) -> tuple[SquadState, list[str]]:
    by_id = {p.id: p for p in catalog}
    bought = purchase_costs(transfers)
    players: list[SquadPlayerIn] = []
    for pick in picks_payload.get("picks") or []:
        el = by_id.get(pick["element"])
        if not el:
            continue
        selling = pick.get("selling_price")
        purchase = pick.get("purchase_price")
        if selling is None and el.id in bought:
            purchase = bought[el.id]
            selling = selling_price(el.now_cost, purchase)
        players.append(
            SquadPlayerIn(
                name=el.web_name,
                team=el.team_short,
                element_id=el.id,
                purchase_cost=purchase if isinstance(purchase, int) else None,
                selling_price=selling if isinstance(selling, int) else None,
                is_captain=bool(pick.get("is_captain")),
                is_vice_captain=bool(pick.get("is_vice_captain")),
                position_on_pitch=pick.get("position"),
            )
        )
    event = next_event or 1
    notes: list[str] = []
    if history_payload is not None:
        chips, chip_note = chips_for_gameweek(
            history_payload,
            event,
            half_last_gw=half_last_gw,
            half_second_gw=half_second_gw,
        )
        free, ft_note = infer_free_transfers(history_payload, event)
        notes.extend([ft_note, chip_note])
    else:
        chips = ChipState()
        free = 1
        notes.append("Free transfers assumed to be 1 (no entry history).")
    if transfers is not None and next_event is not None:
        bank, bank_note = bank_after_open_transfers(entry_payload, transfers, next_event)
        notes.append(bank_note)
    else:
        bank = int(entry_payload.get("last_deadline_bank") or 0)
        notes.append("Bank is the last deadline bank.")
    squad = SquadState(
        bank=bank,
        players=players,
        free_transfers=free,
        hits_willing=0,
        chips=chips,
        team_id=entry_payload.get("id"),
    )
    return squad, notes
