from fpl_team_creator.recommend import format_recommendation
from fpl_team_creator.schema import PlayerView, Recommendation


def _p(pid, name, pos=3, team="ARS", xpts=10.0) -> PlayerView:
    return PlayerView(
        id=pid,
        web_name=name,
        full_name=name,
        team_id=1,
        team_short=team,
        element_type=pos,
        now_cost=70,
        cost_change_start=0,
        status="a",
        news="",
        chance_next=100,
        minutes=270,
        starts=3,
        form=4.0,
        ppg=4.0,
        ep_next=4.0,
        selected_by=5.0,
        xg=1.0,
        xa=0.4,
        xgc=1.0,
        defensive_contribution=8.0,
        saves=0,
        xpts=xpts,
        raw={},
    )


def test_format_recommendation_has_in_out_sections():
    squad = [
        _p(1, "Raya", 1),
        _p(2, "A", 2),
        _p(3, "B", 2),
        _p(4, "C", 2),
        _p(5, "D", 2),
        _p(6, "E", 2),
        _p(7, "M1", 3),
        _p(8, "M2", 3),
        _p(9, "M3", 3),
        _p(10, "M4", 3),
        _p(11, "M5", 3),
        _p(12, "F1", 4),
        _p(13, "F2", 4),
        _p(14, "F3", 4),
        _p(15, "Kinsky", 1),
    ]
    outgoing = _p(99, "Semenyo", 3, "MCI", xpts=4.0)
    incoming = _p(98, "Cherki", 3, "MCI", xpts=12.0)
    rec = Recommendation(
        mode="transfers",
        gameweek=5,
        squad=squad,
        xi=squad[:11],
        bench=squad[11:],
        captain_id=7,
        vice_id=8,
        transfers_out=[outgoing],
        transfers_in=[incoming],
        hits=0,
        bank_after=5,
        squad_cost=990,
        xpts=80.0,
        xpts_no_hit=78.0,
        chip=None,
        notes=[],
        differentials=[],
    )
    text = format_recommendation(rec)
    assert "Players out" in text
    assert "Players in" in text
    assert "Out: Semenyo" in text
    assert "In: Cherki" in text
    assert "Why:" in text
    assert "Starting eleven" in text
    assert "Captain" in text
    assert "\u2212" not in text


def _rec(**kwargs) -> Recommendation:
    squad = [
        _p(1, "Raya", 1),
        _p(2, "A", 2),
        _p(3, "B", 2),
        _p(4, "C", 2),
        _p(5, "D", 2),
        _p(6, "E", 2),
        _p(7, "M1", 3),
        _p(8, "M2", 3),
        _p(9, "M3", 3),
        _p(10, "M4", 3),
        _p(11, "M5", 3),
        _p(12, "F1", 4),
        _p(13, "F2", 4),
        _p(14, "F3", 4),
        _p(15, "Kinsky", 1),
    ]
    outgoing = _p(99, "Semenyo", 3, "MCI", xpts=4.0)
    incoming = _p(98, "Cherki", 3, "MCI", xpts=12.0)
    base = dict(
        mode="transfers",
        gameweek=5,
        squad=squad,
        xi=squad[:11],
        bench=squad[11:],
        captain_id=7,
        vice_id=8,
        transfers_out=[outgoing],
        transfers_in=[incoming],
        hits=0,
        bank_after=5,
        squad_cost=990,
        xpts=80.0,
        xpts_no_hit=78.0,
        chip=None,
        notes=[],
        differentials=[],
    )
    base.update(kwargs)
    return Recommendation(**base)


def test_html_report_overwrites_latest(tmp_path, monkeypatch):
    from fpl_team_creator import html_report
    from fpl_team_creator.report_context import ReportMeta

    monkeypatch.setattr(html_report, "REPORTS", tmp_path)
    monkeypatch.setattr(html_report, "LATEST_PATH", tmp_path / "latest.html")
    monkeypatch.setattr(html_report, "SAVED_DIR", tmp_path / "saved")
    first = html_report.write_latest([_rec(gameweek=4)])
    assert "Gameweek 4" in first.read_text(encoding="utf-8")
    second = html_report.write_latest([_rec(gameweek=5)])
    assert first == second
    text = second.read_text(encoding="utf-8")
    assert "Gameweek 5" in text
    assert "Gameweek 4" not in text
    assert "transfer-board" in text
    assert "chart-budget" in text
    assert "chart-xpts" in text
    assert "fa-arrow-right" in text
    assert "Semenyo" in text
    assert "Cherki" in text
    assert "overwritten every time" in text.lower()
    saved = html_report.save_snapshot([_rec(gameweek=5)])
    assert saved.parent.name == "saved"
    assert "will not be overwritten" in saved.read_text(encoding="utf-8")


def test_html_report_shows_bank_before(tmp_path, monkeypatch):
    from fpl_team_creator import html_report
    from fpl_team_creator.report_context import ReportMeta

    monkeypatch.setattr(html_report, "REPORTS", tmp_path)
    monkeypatch.setattr(html_report, "LATEST_PATH", tmp_path / "latest.html")
    path = html_report.write_latest([_rec()], meta=[ReportMeta(bank_before=20)])
    text = path.read_text(encoding="utf-8")
    assert "£2.0m" in text
    assert "£0.5m" in text


def test_build_transfer_pairs():
    from fpl_team_creator.report_context import build_transfer_pairs

    rec = _rec()
    pairs = build_transfer_pairs(rec)
    assert len(pairs) == 1
    assert pairs[0]["out"]["name"] == "Semenyo"
    assert pairs[0]["in"]["name"] == "Cherki"
    assert pairs[0]["xpts_delta"] == 8.0
    assert pairs[0]["why_out"]
    assert pairs[0]["why_in"]
