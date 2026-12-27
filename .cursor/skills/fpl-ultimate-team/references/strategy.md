# FPL strategy heuristics

Use these after the optimizer returns a legal squad. Do not break squad, club, or formation rules. Chip windows come from `python -m fpl_team_creator config`, not from a memorised gameweek number.

## What the solver is doing

- It picks the 15, then a lineup and captain **for each gameweek** in the horizon. Bench players are worth a fraction of a starter (the second keeper almost nothing).
- A free transfer you do not use has a small value, because up to 5 can be banked. Do not spend one for a marginal upgrade.
- Hits are off unless `hits_willing` or `--hits` is set. When they are on, each extra transfer costs `hit_cost` (4 by default) inside the objective. A hit has to beat that, not a vague extra target.
- Free Hit uses one gameweek. Wildcard uses at least six.
- Doubles add every fixture, including the captain and Triple Captain. Blanks are zero.

## Minutes, flags, prices

- Trust start rate, not “100% available”. Two starts in fourteen games is a rotation pick.
- “Unknown return” and a 0% flag are not transfer targets. “Expected back” only scores gameweeks after that date.
- Price projections are a tie-break (buy before a rise, don’t chase a fall). They are not points.
- If attack/defence strengths are 0, the tool says so and uses official difficulty plus team xG. An easy fixture must outscore a hard one.
- Goalkeeper and defender clean sheets and goals-conceded penalties come from a Poisson on opponent expected goals (team xG/xGC, home and away). A busy keeper's save points should not beat a clearly stronger home clean-sheet fixture. A single missed match does not turn a fit regular starter into a rotation risk.

## Profiles

- **conservative:** tilt to high ownership
- **balanced:** raw expected points (default)
- **differential:** a small boost under ~20% owned. Keep a few, not fifteen

## Chips

Read `chips` output. In general:

- Bench Boost when the bench has fixtures, often on a double or just after a Wildcard. If the top two Bench Boost weeks are within 2.0 xPts, the `chips` output calls it a near-tie and lists each bench player's fixture and clean-sheet chance. Do not treat the slightly higher week as a clear winner.
- Free Hit for a blank or a one-week double, never the first gameweek, and not on both sides of the half-time deadline
- Triple Captain on the best captain gameweek (home, weak opponent, or a double), not automatically this week
- Wildcard when the 15 is structurally wrong. Play it inside the current half, before the deadline, not “in gameweeks 4–6” as a rule

One chip per gameweek. Unused first-half chips do not carry over.

## Captain and bench

Captain the highest projected starter with a real chance of playing. Vice is the next safest starter. If the XI has only three defenders, the first outfield sub should be a defender.

## How to explain it

The chat reply is the short bullet list in SKILL.md (gameweek, moves, bank, captain, chip, link to the HTML). The HTML report and the CLI prose carry the full sentences. Do not paste both.
