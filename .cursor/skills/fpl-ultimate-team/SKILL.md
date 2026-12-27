---
name: fpl-ultimate-team
description: >-
  Builds and improves Fantasy Premier League (FPL) squads from a screenshot,
  pasted names, budget, chips, or Team ID. Recommends gameweek transfers,
  captain, starting XI, bench order, and chip play (wildcard, free hit, bench
  boost, triple captain). Use when the user mentions FPL, Fantasy Premier League,
  a gameweek, captain, who to transfer in or out, price changes, wildcard, free
  hit, bench boost, triple captain, or attaches a Pick Team / My Team screenshot.
---

# FPL Ultimate Team

Personal FPL helper. Public FPL JSON only — do not log into the user's FPL account.

**Setup for humans:** [README.md](README.md). If the package is not installed, run commands through [scripts/run_cli.py](scripts/run_cli.py). That wrapper puts `src` on `PYTHONPATH` with `os.pathsep` and sets `PYTHONIOENCODING`.

Season rules load from the live FPL API. Override with `config/season.json` or `--config` (a missing file is an error).

Read [references/rules.md](references/rules.md), [references/apis.md](references/apis.md), and [references/strategy.md](references/strategy.md) before recommending.

## Workflow

1. **Refresh** if the cache may be stale (6h+, or 1h within a day of the deadline) or the user asks:

```text
python .cursor/skills/fpl-ultimate-team/scripts/run_cli.py refresh
python .cursor/skills/fpl-ultimate-team/scripts/run_cli.py config
```

2. **Squad.** Screenshot of Pick Team / Transfers / My Team, pasted names, or a public Team ID. From a screenshot extract all 15 names and clubs. Then **confirm** free transfers (0–5), bank, hit tolerance, and which chips are still available. Hits are **off** unless the user wants them (`hits_willing` / `--hits`). If a screenshot hides any of those, ask before solving and state the assumption in the reply. Do not assume 1 FT when it is not on screen.

3. **Match names** if needed. Empty names fail before any API call. Stop on `unmatched`.

```text
python .cursor/skills/fpl-ultimate-team/scripts/run_cli.py parse-names --names "Salah,Haaland,Raya" --teams "LIV,MCI,ARS"
```

4. Write `fpl-team-creator/examples/squad.working.json` (gitignored). Bank is tenths (`8` or `£0.8m` → £0.8m). Exactly 15 players. Reuse that file and `data/session.json` until the user sends a new squad.

5. **Optimize.** Default mode is `transfers`, not a blank draft. Always pass `--quiet-text` unless the user asked for text. On failure, quote the `Fix:` line.

```text
python .cursor/skills/fpl-ultimate-team/scripts/run_cli.py recommend --squad examples/squad.working.json --mode transfers --horizon 3 --profile balanced --quiet-text
```

Pass `--free-transfers`, `--bank`, `--hits`, and `--chips` when you confirmed them. `--team-id` reads public history (free transfers, chips by half) and transfers (purchase prices). Still confirm FT and bank with the user when the inference note is uncertain.

Free Hit is solved for **one** gameweek. Wildcard uses a longer horizon (at least 6). That command rewrites `fpl-team-creator/reports/latest.html`. Add `--save-report` only if the user asked to keep a copy.

6. **Chips.** Run the planner and use it. It scans the next gameweeks for blanks and doubles, compares Bench Boost, Triple Captain, Free Hit and Wildcard, keeps first-half chips inside the first-half deadline, and will not play Free Hit on both sides of that deadline. If the top two Bench Boost weeks are within 2.0 xPts, say it is a near-tie and mention both benches' fixtures and clean-sheet chances.

```text
python .cursor/skills/fpl-ultimate-team/scripts/run_cli.py chips --squad examples/squad.working.json --horizon 8
```

7. **Sanity-check** the JSON notes before you reply. Say so if a suggested player has a low start rate, an unknown return date, or a flag, or if the captain is not the clear premium because of a blank or a double. Do not hide those to keep the reply short.

## Reply

4–6 bullets, plus a watch-out line when something was assumed or looks wrong:

- **Gameweek + mode**, and whether a hit was taken (default: no)
- **Top moves** — up to 3 OUT → IN pairs
- **Bank after** and **projected points**
- **Captain** and the chip call (which chip, which gameweek, or hold)
- **Link:** `fpl-team-creator/reports/latest.html`

State assumed FT, bank, hits, and chips in the watch-out when they were not on the screenshot.

Text-only: omit `--quiet-text` and paste the CLI sections. Two plans (hit vs no-hit): run both and put both in one HTML file.

## Hardening

- Coerce inputs (bank `£0.8m`, mode aliases `wc`/`fh`). Horizon is 1–8.
- Do not paste tracebacks. `[fpl]` stderr is progress.
- Do not write API keys into files. Logs stay in `data/logs/skill.jsonl`.
- After Python edits: `python -m pytest tests/ -q` from `fpl-team-creator/` with `PYTHONPATH=src`.

## Out of scope

Submitting transfers, scraping Understat/FBref, Draft/Challenge/Last Fan Standing, other managers' entry URLs.
