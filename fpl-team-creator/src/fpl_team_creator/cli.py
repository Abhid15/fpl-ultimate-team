from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fpl_team_creator.fetch import FplClient
from fpl_team_creator.firecrawl_rules import refresh_rules
from fpl_team_creator.html_report import save_snapshot, write_latest
from fpl_team_creator.parse import match_players
from fpl_team_creator.recommend import format_recommendation, recommend, recommend_from_team_id
from fpl_team_creator.report_context import ReportMeta
from fpl_team_creator.schema import RecommendRequest, SquadPlayerIn, SquadState


def _load_squad(path: Path) -> SquadState:
    return SquadState.model_validate_json(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fpl-team-creator", description="FPL Ultimate Team CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    rec = sub.add_parser("recommend", help="Build or improve a squad")
    rec.add_argument("--squad", type=Path, help="Path to squad JSON")
    rec.add_argument("--team-id", type=int, help="Public FPL entry ID")
    rec.add_argument(
        "--mode",
        default="transfers",
        choices=["fresh", "transfers", "free_hit", "bench_boost", "triple_captain", "wildcard"],
    )
    rec.add_argument("--horizon", type=int, default=3)
    rec.add_argument("--profile", default="balanced", choices=["conservative", "balanced", "differential"])
    rec.add_argument("--max-transfers", type=int, default=None)
    rec.add_argument("--json", action="store_true")
    rec.add_argument("--no-html", action="store_true", help="Skip writing reports/latest.html")
    rec.add_argument(
        "--save-report",
        action="store_true",
        help="Also copy a dated HTML snapshot under reports/saved/",
    )
    rec.add_argument(
        "--quiet-text",
        action="store_true",
        help="Skip printing the text report to stdout when HTML is written",
    )

    sub.add_parser("refresh", help="Force-refresh FPL bootstrap + fixtures cache")
    sub.add_parser("firecrawl-rules", help="Scrape official help/Scout pages (FIRECRAWL_API_KEY)")

    parse = sub.add_parser("parse-names", help="Match pasted names to FPL IDs")
    parse.add_argument("--names", required=True, help="Comma-separated player names")
    parse.add_argument("--teams", default="", help="Optional comma-separated team shorts aligned with names")

    args = parser.parse_args(argv)

    if args.cmd == "refresh":
        client = FplClient()
        client.bootstrap(force=True)
        client.fixtures(force=True)
        print("Refreshed bootstrap-static and fixtures cache.")
        return 0

    if args.cmd == "firecrawl-rules":
        print(refresh_rules())
        return 0

    if args.cmd == "parse-names":
        client = FplClient()
        catalog = client.players()
        names = [n.strip() for n in args.names.split(",") if n.strip()]
        teams = [t.strip() for t in args.teams.split(",")] if args.teams else []
        items = [
            SquadPlayerIn(name=n, team=teams[i] if i < len(teams) and teams[i] else None)
            for i, n in enumerate(names)
        ]
        matched, unmatched = match_players(items, catalog)
        for item, player in matched:
            print(f"{item.name} -> {player.id} {player.web_name} {player.team_short} {player.now_cost}")
        if unmatched:
            print("Unmatched:", ", ".join(unmatched), file=sys.stderr)
            return 1
        return 0

    if args.cmd == "recommend":
        squad_state: SquadState | None = None
        if args.team_id:
            rec_out, squad_state, _ = recommend_from_team_id(
                args.team_id, args.mode, args.horizon, args.profile
            )
        else:
            if args.squad:
                squad_state = _load_squad(args.squad)
            elif args.mode != "fresh":
                parser.error("--squad or --team-id is required unless --mode fresh")
            req = RecommendRequest(
                squad=squad_state,
                mode=args.mode,
                horizon=args.horizon,
                profile=args.profile,
                max_transfers=args.max_transfers,
            )
            rec_out, _ = recommend(req)
        report_meta: list[ReportMeta] | None = None
        if squad_state is not None:
            report_meta = [ReportMeta(bank_before=squad_state.bank)]
        if not args.no_html:
            latest = write_latest([rec_out], meta=report_meta)
            extra = ""
            if args.save_report:
                saved = save_snapshot([rec_out], meta=report_meta)
                extra = f" Saved copy: {saved}"
            print(f"HTML report (rewritten): {latest}.{extra}", file=sys.stderr)
        if args.json:
            print(
                json.dumps(
                    {
                        "gameweek": rec_out.gameweek,
                        "mode": rec_out.mode,
                        "xpts": rec_out.xpts,
                        "hits": rec_out.hits,
                        "captain": rec_out.captain_id,
                        "vice": rec_out.vice_id,
                        "xi": [p.web_name for p in rec_out.xi],
                        "bench": [p.web_name for p in rec_out.bench],
                        "in": [p.web_name for p in rec_out.transfers_in],
                        "out": [p.web_name for p in rec_out.transfers_out],
                        "notes": rec_out.notes,
                    },
                    indent=2,
                )
            )
        elif not (args.quiet_text and not args.no_html):
            print(format_recommendation(rec_out))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
