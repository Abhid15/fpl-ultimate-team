from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

from pydantic import ValidationError

from fpl_team_creator.chips import format_plan, plan_chips
from fpl_team_creator.coerce import parse_bank, parse_int
from fpl_team_creator.envload import load_dotenv
from fpl_team_creator.errors import FplError, format_validation_error
from fpl_team_creator.fetch import FplClient
from fpl_team_creator.firecrawl_rules import refresh_rules
from fpl_team_creator.html_report import save_snapshot, write_latest
from fpl_team_creator.output import recommendation_payload
from fpl_team_creator.parse import match_players
from fpl_team_creator.recommend import (
    entry_squad,
    format_recommendation,
    load_catalog,
    recommend,
    recommend_from_team_id,
    resolve_current,
)
from fpl_team_creator.report_context import ReportMeta
from fpl_team_creator.schema import RecommendRequest, SquadPlayerIn, SquadState
from fpl_team_creator.season_config import init_season_config
from fpl_team_creator.session import write_session
from fpl_team_creator.telemetry import configure, debug_enabled, emit, progress, span


def _load_squad(path: Path) -> SquadState:
    if not path.exists():
        raise FplError(
            f"Squad file not found: {path}",
            code="squad_missing",
            hint="Write examples/squad.working.json with 15 names, bank (8 = £0.8m), and free_transfers.",
        )
    try:
        return SquadState.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise FplError(
            format_validation_error(exc),
            code="invalid_squad",
            hint="Bank is tenths of a million (8 = £0.8m). Include exactly 15 player objects.",
        ) from exc
    except OSError as exc:
        raise FplError(
            f"Could not read squad file: {path}",
            code="squad_unreadable",
            hint="Check the path and file encoding (UTF-8).",
        ) from exc


_CHIP_ALIASES = {
    "wildcard": "wildcard",
    "wc": "wildcard",
    "freehit": "free_hit",
    "free_hit": "free_hit",
    "fh": "free_hit",
    "bboost": "bench_boost",
    "bench_boost": "bench_boost",
    "bb": "bench_boost",
    "3xc": "triple_captain",
    "triple_captain": "triple_captain",
    "tc": "triple_captain",
}


def _parse_chip_spec(spec: str) -> dict[str, bool]:
    chosen: set[str] = set()
    unknown: list[str] = []
    for part in spec.split(","):
        key = part.strip().lower().replace("-", "_").replace(" ", "_")
        if not key:
            continue
        if key not in _CHIP_ALIASES:
            unknown.append(part.strip())
        else:
            chosen.add(_CHIP_ALIASES[key])
    if unknown:
        raise FplError(
            "Unknown chip(s): " + ", ".join(unknown),
            code="invalid_chips",
            hint="Use wildcard, free_hit, bench_boost, triple_captain (or wc, fh, bb, tc).",
        )
    return {name: name in chosen for name in ("wildcard", "free_hit", "bench_boost", "triple_captain")}


def _apply_squad_flags(squad: SquadState, args: argparse.Namespace) -> SquadState:
    data = squad.model_dump()
    if getattr(args, "free_transfers", None) is not None:
        data["free_transfers"] = parse_int(args.free_transfers, lo=0, hi=5)
    if getattr(args, "bank", None) is not None:
        data["bank"] = parse_bank(args.bank)
    if getattr(args, "hits", None) is not None:
        data["hits_willing"] = parse_int(args.hits, lo=0, hi=5)
    if getattr(args, "chips", None):
        data["chips"].update(_parse_chip_spec(args.chips))
    return SquadState.model_validate(data)


def _init_config(config_path: Path | None, force_refresh: bool = False) -> None:
    if config_path is not None and not config_path.exists():
        raise FplError(
            f"Config file not found: {config_path}",
            code="config_missing",
            hint="Pass an existing JSON file to --config, or omit the flag to use the live FPL rules.",
        )
    progress("Loading season rules from FPL API" + (" (force refresh)" if force_refresh else ""))
    client = FplClient()
    bootstrap = client.bootstrap(force=force_refresh)
    init_season_config(bootstrap, config_path)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fpl-team-creator", description="FPL Ultimate Team CLI")
    parser.add_argument(
        "--config",
        type=Path,
        help="Season overrides JSON (default: config/season.json or FPL_SEASON_CONFIG env)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print JSON telemetry to stderr (also FPL_DEBUG=1)",
    )
    parser.add_argument(
        "--quiet-progress",
        action="store_true",
        help="Hide [fpl] step logs on stderr",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    rec = sub.add_parser("recommend", help="Build or improve a squad")
    rec.add_argument("--squad", type=Path, help="Path to squad JSON")
    rec.add_argument("--team-id", type=int, help="Public FPL entry ID")
    rec.add_argument(
        "--mode",
        default="transfers",
        help="fresh | transfers | free_hit | bench_boost | triple_captain | wildcard (aliases: wc, fh)",
    )
    rec.add_argument("--horizon", default="3", help="Gameweeks to model (1-8, default 3)")
    rec.add_argument("--profile", default="balanced", help="conservative | balanced | differential")
    rec.add_argument("--max-transfers", default=None)
    rec.add_argument("--free-transfers", default=None, help="Override free transfers (0-5). Hits stay off unless --hits is set.")
    rec.add_argument("--bank", default=None, help="Override bank (tenths, or £0.8m)")
    rec.add_argument("--hits", default=None, help="Hits willing to take. Default is 0 (no hits).")
    rec.add_argument(
        "--chips",
        default=None,
        help="Comma list of chips still available: wildcard,free_hit,bench_boost,triple_captain",
    )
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

    chips = sub.add_parser("chips", help="Compare chip value over the next gameweeks")
    chips.add_argument("--squad", type=Path, help="Path to squad JSON")
    chips.add_argument("--team-id", type=int, help="Public FPL entry ID")
    chips.add_argument("--horizon", default="8", help="Gameweeks to scan (1-8)")
    chips.add_argument("--free-transfers", default=None)
    chips.add_argument("--bank", default=None)
    chips.add_argument("--hits", default=None)
    chips.add_argument("--chips", default=None, help="Chips still available")
    chips.add_argument("--json", action="store_true")

    sub.add_parser("refresh", help="Force-refresh FPL bootstrap + fixtures cache")
    sub.add_parser("firecrawl-rules", help="Scrape official help/Scout pages (FIRECRAWL_API_KEY)")
    sub.add_parser("config", help="Print effective season settings (API + overrides)")

    parse = sub.add_parser("parse-names", help="Match pasted names to FPL IDs")
    parse.add_argument("--names", required=True, help="Comma-separated player names")
    parse.add_argument("--teams", default="", help="Optional comma-separated team shorts aligned with names")
    return parser


def _dispatch(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    config_path = getattr(args, "config", None)

    if args.cmd == "config":
        _init_config(config_path)
        from fpl_team_creator.season_config import get_config

        print(json.dumps(get_config().to_dict(), indent=2))
        return 0

    if args.cmd == "refresh":
        with span("refresh"):
            _init_config(config_path, force_refresh=True)
            client = FplClient()
            client.fixtures(force=True)
        print("Refreshed bootstrap-static and fixtures cache.")
        return 0

    if args.cmd == "firecrawl-rules":
        print(refresh_rules())
        return 0

    if args.cmd == "parse-names":
        names = [n.strip() for n in args.names.split(",") if n.strip()]
        if not names:
            raise FplError(
                "No player names to match.",
                code="empty_names",
                hint='Pass --names "Salah,Haaland,Raya".',
            )
        _init_config(config_path)
        client = FplClient()
        catalog = client.players()
        teams = [t.strip() for t in args.teams.split(",")] if args.teams else []
        items = [
            SquadPlayerIn(name=n, team=teams[i] if i < len(teams) and teams[i] else None)
            for i, n in enumerate(names)
        ]
        matched, unmatched = match_players(items, catalog)
        payload = {
            "ok": not unmatched,
            "schema_version": 1,
            "matched": [
                {
                    "input": item.name,
                    "id": player.id,
                    "web_name": player.web_name,
                    "team": player.team_short,
                    "now_cost": player.now_cost,
                }
                for item, player in matched
            ],
            "unmatched": unmatched,
        }
        print(json.dumps(payload, indent=2))
        if unmatched:
            print(
                "Fix: add club shorts with --teams, then rewrite examples/squad.working.json.",
                file=sys.stderr,
            )
            return 1
        return 0

    if args.cmd == "chips":
        if args.team_id is None and not args.squad:
            parser.error("--squad or --team-id is required")
        _init_config(config_path)
        horizon = parse_int(args.horizon, default=8, lo=1, hi=8)
        client = FplClient()
        if args.team_id is not None:
            squad_state = _apply_squad_flags(entry_squad(args.team_id, client)[0], args)
        else:
            squad_state = _apply_squad_flags(_load_squad(args.squad), args)
        catalog, gw, _, _, fixtures, teams, _ = load_catalog(
            client, horizon, "balanced", use_overlay=False
        )
        current, unmatched = resolve_current(squad_state, catalog)
        if unmatched:
            raise FplError(
                "Could not match: " + ", ".join(unmatched),
                code="unmatched_players",
                hint="Add club shorts and try again.",
            )
        plan = plan_chips(
            squad=[player for player, _ in current],
            fixtures=fixtures,
            team_ids=list(teams),
            next_event=gw,
            chips=squad_state.chips,
            horizon=horizon,
            teams=teams,
            players=catalog,
        )
        if args.json:
            print(json.dumps(plan, indent=2))
        else:
            print(format_plan(plan))
        return 0

    if args.cmd == "recommend":
        squad_state: SquadState | None = None
        rec_out = None
        if args.team_id is not None:
            if args.team_id < 1:
                raise FplError(
                    "Team ID must be a positive integer.",
                    code="invalid_team_id",
                    hint="Use your public FPL entry number from the URL, not a password.",
                )
            _init_config(config_path)
            rec_out, squad_state, _ = recommend_from_team_id(
                args.team_id, args.mode, args.horizon, args.profile
            )
            if any(
                getattr(args, name, None) is not None
                for name in ("free_transfers", "bank", "hits", "chips")
            ):
                squad_state = _apply_squad_flags(squad_state, args)
                req = RecommendRequest(
                    squad=squad_state,
                    mode=args.mode,
                    horizon=args.horizon,
                    profile=args.profile,
                    max_transfers=args.max_transfers,
                )
                rec_out, _ = recommend(req)
        else:
            if args.squad:
                squad_state = _apply_squad_flags(_load_squad(args.squad), args)
            elif str(args.mode).strip().lower() not in {"fresh", ""}:
                parser.error("--squad or --team-id is required unless --mode fresh")
            try:
                req = RecommendRequest(
                    squad=squad_state,
                    mode=args.mode,
                    horizon=args.horizon,
                    profile=args.profile,
                    max_transfers=args.max_transfers,
                )
            except ValidationError as exc:
                raise FplError(
                    format_validation_error(exc),
                    code="invalid_request",
                    hint="horizon is 1-8; mode is transfers/wildcard/free_hit/bench_boost/triple_captain/fresh.",
                ) from exc
            _init_config(config_path)
            rec_out, _ = recommend(req)
        report_meta: list[ReportMeta] | None = None
        if squad_state is not None:
            report_meta = [ReportMeta(bank_before=squad_state.bank)]
        latest = None
        if not args.no_html:
            latest = write_latest([rec_out], meta=report_meta)
            extra = ""
            if args.save_report:
                saved = save_snapshot([rec_out], meta=report_meta)
                extra = f" Saved copy: {saved}"
            print(f"HTML report (rewritten): {latest}.{extra}", file=sys.stderr)
        write_session(
            {
                "cmd": "recommend",
                "mode": rec_out.mode,
                "gameweek": rec_out.gameweek,
                "squad_path": str(args.squad) if args.squad else None,
                "team_id": args.team_id,
                "report": str(latest) if latest else None,
            }
        )
        payload = recommendation_payload(rec_out)
        if args.json:
            print(json.dumps(payload, indent=2))
        elif not (args.quiet_text and not args.no_html):
            print(format_recommendation(rec_out))
        return 0

    return 1


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = _build_parser()
    args = parser.parse_args(argv)
    configure(debug=bool(getattr(args, "debug", False)), quiet_progress=bool(getattr(args, "quiet_progress", False)))
    emit("cli.start", cmd=getattr(args, "cmd", None))
    try:
        status = _dispatch(args, parser)
        emit("cli.end", cmd=args.cmd, status=status, ok=status == 0)
        return status
    except FplError as exc:
        emit("cli.end", cmd=args.cmd, ok=False, code=exc.code)
        print(exc.user_message(), file=sys.stderr)
        return exc.status
    except ValidationError as exc:
        wrapped = FplError(format_validation_error(exc), code="invalid_input")
        emit("cli.end", cmd=args.cmd, ok=False, code=wrapped.code)
        print(wrapped.user_message(), file=sys.stderr)
        return 1
    except Exception as exc:
        emit("cli.end", cmd=args.cmd, ok=False, error=type(exc).__name__)
        print("The FPL tool hit an unexpected error.", file=sys.stderr)
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        print("Fix: re-run with --debug for a traceback, or file an issue with that message.", file=sys.stderr)
        if debug_enabled():
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
