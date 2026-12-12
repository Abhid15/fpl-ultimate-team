---
name: fpl-ultimate-team
description: >-
  Builds and improves Fantasy Premier League (FPL) squads from a screenshot,
  pasted names, budget, chips, or Team ID. Recommends transfers, XI, captain, bench
  order, and chip play using the official FPL API optimizer. Use when the user
  mentions FPL, Fantasy Premier League, wildcard, free hit, bench boost, triple
  captain, transfers, or attaches a Pick Team / My Team screenshot.
---

# FPL Ultimate Team

Personal FPL helper. Public FPL JSON only — do not log into the user's FPL account.

**Setup and usage for humans:** see [README.md](README.md).

Season rules load from the **live FPL API** at startup. Run `python -m fpl_team_creator config` to inspect. Override via `config/season.json` or `--config` when needed. Load optional keys from `fpl-team-creator/.env` (never commit it).

Read [references/rules.md](references/rules.md), [references/apis.md](references/apis.md), and [references/strategy.md](references/strategy.md) before recommending.

## Workflow

1. **Refresh data** if cache may be stale (6h+ or user asks). This also reloads season rules from the API:

```text
cd fpl-team-creator
python -m fpl_team_creator refresh
python -m fpl_team_creator config
```

The `config` command prints budget, chips, scoring, and any overrides from `config/season.json`.

2. **Get squad state** (any mix):
   - Screenshot of Pick Team / Transfers / My Team: read the image, extract 15 names, bank, free transfers, chips. Confirm ambiguous names.
   - Pasted names + `£` remaining + FT + chips.
   - Public **Team ID** (not password):

```text
python -m fpl_team_creator recommend --team-id ID --mode transfers --horizon 3
```

3. **Match names** if needed. Stdout is JSON (`matched` / `unmatched`). Empty names fail before any API call:

```text
python -m fpl_team_creator parse-names --names "Salah,Haaland,Raya" --teams "LIV,MCI,ARS"
```

4. Write `fpl-team-creator/examples/squad.working.json` from the parsed 15 (do not commit secrets). **Normalise before writing:**
   - Bank is tenths of a million (`8` or `£0.8m` both become £0.8m).
   - `free_transfers` 0–5, `hits_willing` 0–5, `horizon` 1–8.
   - Exactly 15 `{ "name", "team" }` objects; club shorts uppercase.
   - Reuse this file and `fpl-team-creator/data/session.json` later in the same conversation unless the user sends a new squad.

5. **Optimize**. Default mid-season mode is `transfers`, not a blank £100m draft. **Always add `--quiet-text`** when you run recommend — the infographic HTML is the full report; do not dump CLI prose into chat. Prefer `--json` when you need to parse moves in code (stable `schema_version: 1`). On failure, quote the CLI `Fix:` line — never a Python traceback.

```text
python -m fpl_team_creator recommend --squad examples/squad.working.json --mode transfers --horizon 3 --profile balanced --quiet-text
```

That command **always overwrites** `fpl-team-creator/reports/latest.html`. Do not ask the user whether to keep it. The next skill run must rewrite that same file.

Only if the user **explicitly** says to save, keep, archive, or snapshot the report, add `--save-report` (writes a dated copy under `reports/saved/` and still rewrites `latest.html`).

Modes: `fresh` | `transfers` | `wildcard` | `free_hit` | `bench_boost` | `triple_captain`

6. **If parse-names returns `unmatched`**, stop and confirm names/clubs with the user before recommend. Do not run the solver on a 14-player squad.

7. **Reply briefly in chat.** The tool generates an infographic at `fpl-team-creator/reports/latest.html` — open that file for transfers, funds, charts, XI, and bench. Do **not** rewrite the long In/Out/Why sections in chat unless the user explicitly asks for a text-only report.

### HTML report (infographic)

- Path: `fpl-team-creator/reports/latest.html`
- **Tool-generated** — Bootstrap layout, transfer board (OUT/IN), fund KPIs, Chart.js + ApexCharts, pitch XI, bench order. Never compose HTML in chat.
- **Rewrite every skill run** (same filename). Never append; never skip the write unless the user said not to generate HTML.
- **Do not save a snapshot** unless the user asked. Snapshots are `--save-report` only.
- If you compare several modes in one run, still write **one** `latest.html` covering those recommendations (call `write_latest([rec1, rec2, ...])` from Python if needed).
- Use `--quiet-text` on every agent-run `recommend` command to skip stdout prose and save tokens.

### Required reply shape (brief)

Keep chat to **4–6 bullets max**:

- **Gameweek + mode** (transfers / Wildcard / Free Hit / etc.) and hit yes/no
- **Top moves** — up to 3 OUT → IN pairs (name only; details are in HTML)
- **Bank after** and **projected pts** (one line)
- **Captain** (+ chip advice if relevant)
- **Link:** tell the user to open `fpl-team-creator/reports/latest.html` for the full infographic

**Watch-outs** only if something needs confirmation (unmatched names, assumed bank/FT, injuries).

If the user asks for **text-only**, omit `--quiet-text` and paste the CLI prose sections (What to do, Players out/in, XI, bench, chips).

If two plans exist (hit vs no-hit, or two modes), run both and write one HTML with both sections; summarize each plan in 2–3 bullets.

## Hardening (always)

1. **Validate & normalise** — do not trust chat or screenshots. Coerce types via squad JSON / CLI (booleans `yes`/`true`, bank `£0.8m`, mode aliases `wc`/`fh`). Horizon is clamped to 1–8; out-of-range must fail with the tool error, not a solver hang.
2. **Fail in the tool, explain in chat** — wrap work in the CLI. If it exits non-zero, tell the user the human message + `Fix:` hint. Do not paste stack traces. `[fpl]` stderr lines are progress, not the report. Add `--debug` only when investigating a bug (`FPL_DEBUG=1` also works).
3. **Context** — reuse `examples/squad.working.json` and `data/session.json` in this conversation. Hydrate `FIRECRAWL_API_KEY` / `API_FOOTBALL_KEY` from the environment or `.env`, never write keys into files.
4. **Logs** — the CLI appends JSON lines to `fpl-team-creator/data/logs/skill.jsonl` (timestamps, status, API timings). Do not dump that file in chat unless debugging.
5. **Output** — `--json` is the parseable contract (`ok`, `schema_version`, `transfers_in`/`out`, `captain`, `xi`, `bench`). Human chat stays the 4–6 bullets above. HTML remains `reports/latest.html`.
6. **Do not skip tests** after you change Python under `fpl-team-creator/`: `python -m pytest tests/ -q`.

## Screenshot parsing

Map shirt/web names to FPL `web_name`. Add team short codes when two Palmers exist. Infer selling prices via `now_cost - cost_change_start` unless Team ID picks include `selling_price`. Flag uncertainty.

## Firecrawl (optional)

If `FIRECRAWL_API_KEY` is set (environment only — never write the key into files):

```text
python -m fpl_team_creator firecrawl-rules
```

If `/en/` shows maintenance, the command still tries `/help` and Premier League news. Do not block the recommendation on scrape failure.

## Out of scope

Submitting transfers to FPL, scraping Understat/FBref, Draft/Challenge/Last Fan Standing, other managers' `entry` URLs.
