from __future__ import annotations

from fpl_team_creator.schema import PlayerView


def why_leave(player: PlayerView) -> str:
    bits = []
    if player.status in {"i", "s", "d", "u", "n"} or (player.chance_next is not None and player.chance_next < 75):
        chance = f"{player.chance_next}%" if player.chance_next is not None else "unclear"
        bits.append(f"minutes look risky (status {player.status}, next-start chance {chance})")
    if player.news:
        bits.append(player.news.rstrip("."))
    if player.ep_next <= 1.5:
        bits.append("the game itself expects almost nothing next week")
    if player.xpts < 12:
        bits.append(f"projected points over this horizon are only {player.xpts:.1f}")
    if not bits:
        bits.append("the cash and squad slot are better used on a higher-upside option")
    return "; ".join(bits) + "."


def why_join(player: PlayerView, replacing: PlayerView | None) -> str:
    bits = [
        f"projected {player.xpts:.1f} points over the horizon",
        f"{player.selected_by:.1f}% owned",
    ]
    if replacing is not None:
        delta = player.xpts - replacing.xpts
        if delta > 0.3:
            bits.append(f"{delta:.1f} more projected points than {replacing.web_name}")
    if player.ep_next >= 4:
        bits.append(f"FPL's own next-week estimate is {player.ep_next:.1f}")
    if player.news:
        bits.append("check the latest team news before confirming")
    return "; ".join(bits) + "."
