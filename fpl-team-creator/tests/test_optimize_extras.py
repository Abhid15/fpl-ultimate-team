from fpl_team_creator.optimize import TRANSFER_HURDLE, _maybe_keep_baseline, align_transfers_by_position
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


def test_align_transfers_pairs_same_position_not_zip_order():
    gk_out = _p(1, 1, 1, 45, 4)
    def_out = _p(2, 2, 2, 50, 5)
    mid_out = _p(3, 3, 3, 70, 6)
    gk_in = _p(11, 1, 4, 45, 8)
    def_in = _p(12, 2, 5, 50, 9)
    mid_in = _p(13, 3, 6, 70, 10)
    outs, ins = align_transfers_by_position(
        [def_out, gk_out, mid_out],
        [gk_in, mid_in, def_in],
    )
    assert [p.element_type for p in outs] == [p.element_type for p in ins]
    assert [p.element_type for p in outs] == [1, 2, 3]
    assert outs[0].id == gk_out.id and ins[0].id == gk_in.id
    assert outs[1].id == def_out.id and ins[1].id == def_in.id
    assert outs[2].id == mid_out.id and ins[2].id == mid_in.id
