# FPL rules

**Source of truth:** live `bootstrap-static`, loaded by `python -m fpl_team_creator config`. The table below matches 2026/27. If `config` disagrees, trust `config`.

## Squad and XI

- Budget £100.0m (`1000` tenths) for a new team
- 15 players: 2 GK, 5 DEF, 5 MID, 3 FWD
- Max **3** from one club
- XI: 1 GK, at least 3 DEF, 2 MID, 1 FWD (and at most 1 GK, 5 DEF, 5 MID, 3 FWD)

## Transfers

- 1 free transfer each gameweek, **banked up to 5** (`1 + max_extra_free_transfers`)
- Hits are **off unless you ask**. Each hit is **−4** (or `hit_cost` from config) on that gameweek
- Selling price: `now_cost` if it fell, otherwise purchase price plus half the profit, rounded down
- Unknown purchase price: `now_cost - cost_change_start`, unless Team ID transfers give `element_in_cost`
- Wildcard and Free Hit: unlimited transfers that gameweek. Free Hit reverts afterwards

## Chips

Two sets. The first set must be played by the deadline of `chip_half_last_gw` (2026/27: GW19, 13:30 GMT Saturday 2 January 2027). Anything left then is gone. The second set starts the next gameweek.

- One chip per gameweek
- **Wildcard:** unlimited permanent transfers
- **Free Hit:** this gameweek only. Not allowed in the first gameweek of the season. A Free Hit in the last gameweek of the first half cannot be followed by a Free Hit in the first gameweek of the second half
- **Bench Boost:** all 15 score
- **Triple Captain:** captain scores ×3

## Scoring (per match)

| Action | GKP | DEF | MID | FWD |
| --- | --- | --- | --- | --- |
| 1–59 minutes | 1 | 1 | 1 | 1 |
| 60+ minutes | 2 | 2 | 2 | 2 |
| Goal | 10 | 6 | 5 | 4 |
| Assist | 3 | 3 | 3 | 3 |
| Clean sheet (60+ mins) | 4 | 4 | 1 | 0 |
| Defensive contribution (cap 2) | — | 2 at 10 CBIT | 2 at 12 CBIRT | 2 at 12 CBIRT |
| 3 saves | 1 | — | — | — |
| Penalty save | 5 | — | — | — |
| Every 2 goals conceded | −1 | −1 | 0 | 0 |
| Yellow / red / own goal / penalty miss | −1 / −3 / −2 / −2 | same | same | same |
| Bonus (BPS) | 1–3 | 1–3 | 1–3 | 1–3 |

Defenders need 10 CBIT (clearances, blocks, interceptions, tackles). Midfielders and forwards need 12 **CBIRT** (those plus recoveries).

Point values for goals, clean sheets, and DefCon come from the API. Thresholds stay in config until the API exposes them.

## Deadlines and autosubs

- Deadline is 90 minutes before the first kick of the gameweek
- Scores lock at 09:00 UK the day after the last match
- Backup GK plays if the starter plays 0 minutes
- Outfield autosubs go left to right and must stay legal. A 3-DEF XI can only be repaired by a defender
- Captain doubles. Vice only if the captain plays 0. If both play 0, no double

## Overrides

`config/season.json` or `--config`. A path that does not exist is an error.

```json
{
  "hit_cost": 4,
  "transfer_hurdle": 1.5,
  "defcon": { "enabled": true, "threshold_def": 10, "threshold_mid_fwd": 12 }
}
```
