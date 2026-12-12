# FPL Ultimate Team — Skill README

Cursor skill + local Python tool for **Fantasy Premier League 2026/27**: transfers, wildcard rebuilds, captain, bench order, and chip advice using the official FPL API.

This is **not** a web app. Recommendations are computed by the CLI; the main deliverable is an **infographic HTML report** at `fpl-team-creator/reports/latest.html`.

---

## Quick start

### 1. Install dependencies

From the repo root:

```powershell
cd fpl-team-creator
pip install -r requirements.txt
```

Python **3.9+** required. On Windows, set `PYTHONPATH` when running manually:

```powershell
$env:PYTHONPATH = "src"
python -m fpl_team_creator recommend --squad examples/squad.working.json --mode transfers --horizon 3 --quiet-text
```

Or use the skill helper script (sets `PYTHONPATH` for you):

```powershell
python .cursor/skills/fpl-ultimate-team/scripts/run_cli.py recommend --squad examples/squad.working.json --mode transfers --horizon 3 --quiet-text
```

### 2. Open the report

After every `recommend` run, open:

**`fpl-team-creator/reports/latest.html`**

This file is **overwritten** each run. It includes:

- Transfer board (OUT / IN with xPts delta)
- Bank and squad-value KPIs
- Chart.js + ApexCharts
- Pitch XI, bench order, captain / vice
- Collapsible “Why” notes per move

### 3. Ask Cursor

In chat, mention FPL and attach a **Pick Team** screenshot, paste your squad, or give your public **Team ID**. Example prompts:

- “Should I wildcard this week? Here’s my team.” *(attach screenshot)*
- “One transfer for GW5, £0.5m ITB, 1 FT.”
- “Optimize team ID 1234567 for the next 3 GWs.”

The agent should run the CLI and point you to `latest.html` instead of dumping a long text report.

---

## How the skill is used (agents)

When this skill is active, the agent should:

1. Read `references/rules-2026-27.md`, `references/apis.md`, and `references/strategy.md` before advising.
2. Refresh FPL cache if data may be stale (6h+): `python -m fpl_team_creator refresh`
3. Build or load squad state (screenshot, JSON, or Team ID).
4. Run recommend with **`--quiet-text`** so chat stays brief and the HTML carries detail.
5. Reply in **4–6 bullets**: GW, mode, top moves, bank after, captain, link to `latest.html`.
6. **Never** write HTML in chat — the tool generates it.
7. **Never** save a report snapshot unless the user asks (`--save-report`).
8. On CLI errors, quote the `Fix:` hint. Reuse `examples/squad.working.json` in the same chat. Run `pytest` after Python edits.

Full agent workflow lives in [SKILL.md](SKILL.md).

---

## Providing your squad

### Option A — Screenshot (easiest)

Attach your FPL **Pick Team**, **Transfers**, or **My Team** screen. The agent extracts:

- 15 player names
- Bank remaining
- Free transfers (if visible)
- Chips used / available
- Captain and vice (if visible)

Confirm ambiguous names (e.g. two players with similar names).

### Option B — Public Team ID

No password needed — only your public entry ID from the FPL URL:

```text
python -m fpl_team_creator recommend --team-id YOUR_ID --mode transfers --horizon 3 --quiet-text
```

### Option C — Squad JSON

Save your squad to `fpl-team-creator/examples/squad.working.json` (local working file; do not commit secrets):

```json
{
  "bank": 0,
  "free_transfers": 1,
  "hits_willing": 0,
  "chips": {
    "wildcard": true,
    "free_hit": true,
    "bench_boost": true,
    "triple_captain": true,
    "half": "first"
  },
  "players": [
    { "name": "Raya", "team": "ARS" },
    { "name": "Gabriel", "team": "ARS" }
  ]
}
```

| Field | Meaning |
|-------|---------|
| `bank` | Tenths of a million: `15` = £1.5m, `0` = £0.0m |
| `free_transfers` | Banked FTs (1–5) |
| `hits_willing` | Max extra transfers beyond FT the optimizer may take (each costs −4 pts) |
| `players[].name` | FPL `web_name` or full name |
| `players[].team` | 3-letter club code when names are ambiguous (e.g. `SUN` vs `BRE`) |
| `players[].selling_price` | Optional; tenths of £m if you know exact sell price |

See [examples/squad.example.json](../../../fpl-team-creator/examples/squad.example.json) for a full template.

### Match names before optimizing

```text
python -m fpl_team_creator parse-names --names "Salah,Haaland,Raya" --teams "LIV,MCI,ARS"
```

Fix any unmatched names before running `recommend`.

---

## CLI reference

All commands run from `fpl-team-creator/` with `PYTHONPATH=src` (or via `scripts/run_cli.py`).

| Command | Purpose |
|---------|---------|
| `refresh` | Force-refresh FPL bootstrap + fixtures cache |
| `recommend` | Optimize squad and write `reports/latest.html` |
| `parse-names` | Match pasted names to FPL element IDs |
| `firecrawl-rules` | Optional: scrape official help pages (needs `FIRECRAWL_API_KEY`) |

### `recommend` flags

| Flag | Default | Description |
|------|---------|-------------|
| `--squad PATH` | — | Squad JSON file |
| `--team-id ID` | — | Public FPL entry ID (alternative to `--squad`) |
| `--mode` | `transfers` | See modes below |
| `--horizon` | `3` | Gameweeks to project xPts over |
| `--profile` | `balanced` | `conservative` \| `balanced` \| `differential` |
| `--max-transfers N` | — | Cap number of moves |
| `--quiet-text` | off | Skip long text on stdout; use with HTML report |
| `--no-html` | off | Skip writing `latest.html` |
| `--save-report` | off | Also save dated copy under `reports/saved/` |
| `--json` | off | Print machine-readable summary to stdout |

### Modes

| Mode | When to use |
|------|-------------|
| `transfers` | Normal week — 1+ FT, optional hits |
| `wildcard` | Free unlimited transfers; new 15 is permanent |
| `free_hit` | One-week squad; reverts after the GW |
| `bench_boost` | All 15 score; optimizer weights bench minutes |
| `triple_captain` | Captain scores ×3; pick best captain week |
| `fresh` | Blank £100.0m squad from scratch |

### Profiles

- **conservative** — safer picks, lower variance
- **balanced** — default
- **differential** — lower ownership, higher upside

---

## HTML report behaviour

| Path | Behaviour |
|------|-----------|
| `fpl-team-creator/reports/latest.html` | **Always overwritten** on each `recommend` run |
| `fpl-team-creator/reports/saved/` | Dated snapshots **only** when you pass `--save-report` |

The report is self-contained (CDN CSS/JS). Open it in any browser — no server required.

To keep a copy for a specific GW:

```text
python -m fpl_team_creator recommend --squad examples/squad.working.json --mode wildcard --save-report --quiet-text
```

---

## Optional environment variables

Copy `fpl-team-creator/.env.example` and set in your **environment** (never commit keys):

| Variable | Purpose |
|----------|---------|
| `FIRECRAWL_API_KEY` | Refresh official FPL help / Scout pages via `firecrawl-rules` |
| `API_FOOTBALL_KEY` | Injury overlay on player availability |
| `API_FOOTBALL_SEASON` | Season year for API-Football (default `2026`) |

Recommendations work without these — they only enrich notes and rules cache.

---

## Project layout

```text
.cursor/skills/fpl-ultimate-team/
  SKILL.md              ← Agent instructions (Cursor reads this)
  README.md             ← This file (human + setup guide)
  references/           ← 2026/27 rules, APIs, strategy
  scripts/run_cli.py    ← Wrapper that sets PYTHONPATH

fpl-team-creator/
  src/fpl_team_creator/ ← Python package (optimizer, HTML report)
  examples/             ← squad.working.json, squad.example.json
  reports/latest.html   ← Infographic output (gitignored)
  data/cache/           ← FPL API disk cache (6–12h TTL)
  tests/                ← pytest suite
```

---

## Troubleshooting

**Unmatched player names**  
Add `--teams` in `parse-names`, or put `"team": "XXX"` on each player in squad JSON. Common fix: use FPL shirt names exactly (e.g. `João Pedro` not `J.Pedro`).

**Wrong bank in report**  
Bank must be in **tenths of £m** in JSON (`0` not `0.0`). For Team ID loads, bank comes from the API automatically.

**Empty or stale fixtures**  
Run `python -m fpl_team_creator refresh`.

**Unicode errors on Windows**  
Use `$env:PYTHONIOENCODING = "utf-8"` or the `run_cli.py` wrapper.

**Agent pasted a huge text report**  
Remind it to use `--quiet-text` and open `reports/latest.html`. Ask for “text-only” if you want the prose version in chat.

**Tests**  

```powershell
cd fpl-team-creator
$env:PYTHONPATH = "src"
python -m pytest tests/ -v
```

---

## What this skill does not do

- Log into your FPL account or submit transfers
- Scrape Understat / FBref
- Draft, Challenge, or Last Fan Standing formats
- Access other managers’ private data (public Team ID only)

---

## Further reading

- [SKILL.md](SKILL.md) — full agent workflow and reply format
- [references/rules-2026-27.md](references/rules-2026-27.md) — squad rules, chips, DefCon, selling prices
- [references/strategy.md](references/strategy.md) — chip timing and transfer heuristics
- [references/apis.md](references/apis.md) — FPL API endpoints used by the tool
