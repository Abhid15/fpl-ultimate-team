from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from fpl_team_creator.report_context import ReportMeta, build_report_context
from fpl_team_creator.schema import Recommendation

PKG = Path(__file__).resolve().parent
ROOT = PKG.parents[1]
REPORTS = ROOT / "reports"
LATEST_PATH = REPORTS / "latest.html"
SAVED_DIR = REPORTS / "saved"
TEMPLATES = PKG / "templates"
STATIC = PKG / "static"


def _jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html", "xml"]),
    )


def _load_css() -> str:
    return (STATIC / "report.css").read_text(encoding="utf-8")


def render_html(
    recommendations: list[Recommendation],
    rewritten: bool = True,
    meta: list[ReportMeta] | None = None,
) -> str:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    notice = (
        "This file is overwritten every time the FPL skill runs. "
        "Ask to save the report if you want a dated copy kept."
        if rewritten
        else "This is a saved snapshot and will not be overwritten by the next skill run."
    )
    meta_list = meta or [ReportMeta() for _ in recommendations]
    if len(meta_list) < len(recommendations):
        meta_list = meta_list + [ReportMeta()] * (len(recommendations) - len(meta_list))

    reports = [
        build_report_context(rec, m) for rec, m in zip(recommendations, meta_list)
    ]
    charts_json = json.dumps([r["charts"] for r in reports])

    env = _jinja_env()
    template = env.get_template("infographic.html")
    return template.render(
        reports=reports,
        charts_json=charts_json,
        css=_load_css(),
        generated=generated,
        notice=notice,
    )


def write_latest(
    recommendations: list[Recommendation],
    meta: list[ReportMeta] | None = None,
) -> Path:
    """Always replace reports/latest.html."""
    REPORTS.mkdir(parents=True, exist_ok=True)
    html_doc = render_html(recommendations, rewritten=True, meta=meta)
    LATEST_PATH.write_text(html_doc, encoding="utf-8")
    return LATEST_PATH


def save_snapshot(
    recommendations: list[Recommendation],
    meta: list[ReportMeta] | None = None,
) -> Path:
    """Keep a dated copy. Does not stop latest.html from being rewritten."""
    SAVED_DIR.mkdir(parents=True, exist_ok=True)
    html_doc = render_html(recommendations, rewritten=False, meta=meta)
    rec = recommendations[0]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = SAVED_DIR / f"gw{rec.gameweek}-{rec.mode}-{stamp}.html"
    path.write_text(html_doc, encoding="utf-8")
    return path
