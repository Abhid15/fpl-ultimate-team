# FPL strategy heuristics

Apply after the optimizer returns a legal squad. Do not override hard constraints. Chip windows come from `python -m fpl_team_creator config`, not hardcoded GW numbers.

## Structure

- Horizon: next **3–6** Gameweeks of fixtures, not a single opponent.
- 1–2 premiums (often a Haaland-type captain magnet + a premium mid), then value DefCon defenders/mids.
- Max 3 per club. A fourth from a good fixture run is illegal.
- Hits (−4): need roughly **6+ xPts** edge on the horizon vs the no-hit alternative. Prefer banking transfers toward a fixture swing. The optimizer applies a **1.5 xPts hurdle** per free transfer and **−4 per hit** in its objective.

## Default profile

- **conservative**: tilt toward high `selected_by_percent`.
- **balanced**: raw xPts (default).
- **differential**: slight boost to players under ~20% ownership. Keep 2–4 differentials, not a whole unique 15.

## Chips (first half expires at `chip_half_last_gw` from config)

- **Bench Boost**: do not burn on a random midweek GW unless all 15 have minutes. Prefer post-Wildcard or a Double GW.
- **Wildcard**: GW4–6 is the usual first-half window once minutes/set pieces stabilize. Use earlier only if the squad is structurally broken (injuries, 3+ blanks).
- **Free Hit**: blanks and one-week DGWs only — not a normal GW.
- **Triple Captain**: premium home vs weak/promoted side, or a DGW. Official coverage often flags Haaland in easy homes.

One chip per GW. Unused first-half chips die; they do not carry to GW20.

## Captain

Highest xPts in the XI with high `P(start)`. Vice-captain is the second-safest starter, not a differential who might blank.

## Bench

Order outfield by xPts. If the XI has only 3 DEF, put a defender first on the outfield bench so autosubs stay legal.

## Explain in FPL language

Write full sentences. Give **Players out** and **Players in** as separate sections, each player with a why (fixtures, rotation, price, DefCon, clashes). Do not dump raw optimizer lines or markdown tables. Hits vs no-hit belongs in the opening paragraph.
