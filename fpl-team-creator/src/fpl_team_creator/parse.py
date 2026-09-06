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


def squad_from_picks(
    picks_payload: dict,
    entry_payload: dict,
    catalog: list[PlayerView],
    history_payload: dict | None = None,
) -> SquadState:
    by_id = {p.id: p for p in catalog}
    players: list[SquadPlayerIn] = []
    for pick in picks_payload.get("picks") or []:
        el = by_id.get(pick["element"])
        if not el:
            continue
        players.append(
            SquadPlayerIn(
                name=el.web_name,
                team=el.team_short,
                element_id=el.id,
                selling_price=pick.get("selling_price"),
                is_captain=bool(pick.get("is_captain")),
                is_vice_captain=bool(pick.get("is_vice_captain")),
                position_on_pitch=pick.get("position"),
            )
        )
    chips = ChipState()
    chip_plays = (history_payload or {}).get("chips") or []
    used = {c.get("name") for c in chip_plays}
    chips.wildcard = "wildcard" not in used
    chips.free_hit = "freehit" not in used
    chips.bench_boost = "bboost" not in used
    chips.triple_captain = "3xc" not in used
    bank = int(entry_payload.get("last_deadline_bank") or 0)
    return SquadState(
        bank=bank,
        players=players,
        free_transfers=1,
        chips=chips,
        team_id=entry_payload.get("id"),
    )
