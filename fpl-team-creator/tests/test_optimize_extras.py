from fpl_team_creator.optimize import TRANSFER_HURDLE, _maybe_keep_baseline
from fpl_team_creator.schema import PlayerView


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
        xpts_horizon=[xpts / 3] * 3,
        raw={},
    )


def test_maybe_keep_baseline_when_gain_too_small():
    current = [(_p(1, 1, 1, 45, 10), 45), (_p(2, 2, 2, 50, 10), 50)]
    # Marginal swap: tiny xPts gain
    chosen = [_p(1, 1, 1, 45, 10), _p(99, 2, 2, 50, 10.5)]
    kept = _maybe_keep_baseline(chosen, current, {1, 2}, free_transfers=1)
    assert {p.id for p in kept} == {1, 2}


def test_transfer_hurdle_constant_sensible():
    assert TRANSFER_HURDLE >= 1.0
