from fpl_team_creator.optimize import select_squad, select_xi
from fpl_team_creator.schema import PlayerView
from fpl_team_creator.validate import validate_squad, validate_xi


def _p(pid, pos, team, cost, xpts, status="a") -> PlayerView:
    return PlayerView(
        id=pid,
        web_name=f"P{pid}",
        full_name=f"Player {pid}",
        team_id=team,
        team_short=str(team),
        element_type=pos,
        now_cost=cost,
        cost_change_start=0,
        status=status,
        news="",
        chance_next=100,
        minutes=270,
        starts=3,
        form=4.0,
        ppg=4.0,
        ep_next=4.0,
        selected_by=10.0,
        xg=1.0,
        xa=0.4,
        xgc=1.0,
        defensive_contribution=8.0,
        saves=0,
        xpts=xpts,
        raw={},
    )


def test_select_squad_respects_budget_and_counts():
    players = []
    pid = 1
    for team in range(1, 9):
        for pos, n in [(1, 3), (2, 6), (3, 6), (4, 4)]:
            for _ in range(n):
                players.append(_p(pid, pos, team, 45 + (pid % 5), 3.0 + (pid % 7) * 0.2))
                pid += 1
    players.append(_p(900, 4, 1, 150, 12.0))
    picked = select_squad(players, budget=1000)
    assert picked is not None
    assert validate_squad(picked) == []
    assert sum(p.now_cost for p in picked) <= 1000
    xi, bench = select_xi(picked)
    assert validate_xi(xi) == []
    assert len(bench) == 4
