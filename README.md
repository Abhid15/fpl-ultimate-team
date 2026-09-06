# FPL Ultimate Team

Personal Fantasy Premier League (2026/27) helper: a **Cursor skill** plus a **local Python optimizer** that uses the official FPL API.

## What's included

| Path | Purpose |
|------|---------|
| [`fpl-team-creator/`](fpl-team-creator/) | CLI tool — squad optimizer, infographic HTML reports |
| [`.cursor/skills/fpl-ultimate-team/`](.cursor/skills/fpl-ultimate-team/) | Cursor agent skill (workflow + references) |

## Quick start

```powershell
cd fpl-team-creator
pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m fpl_team_creator refresh
python -m fpl_team_creator recommend --squad examples/squad.example.json --mode transfers --horizon 5 --quiet-text
```

Open **`fpl-team-creator/reports/latest.html`** for the full infographic (transfers, funds, fixture ticker, captain shortlist).

Copy `examples/squad.example.json` to `examples/squad.working.json` for your own squad (working file is gitignored).

## Cursor skill

Copy `.cursor/skills/fpl-ultimate-team` into your project's `.cursor/skills/` folder, or open this repo in Cursor. See [`.cursor/skills/fpl-ultimate-team/README.md`](.cursor/skills/fpl-ultimate-team/README.md).

## Optional environment variables

Set in your shell (never commit):

- `FIRECRAWL_API_KEY` — refresh official FPL help pages
- `API_FOOTBALL_KEY` — injury overlay

See `fpl-team-creator/.env.example`.

## Tests

```powershell
cd fpl-team-creator
$env:PYTHONPATH = "src"
python -m pytest tests/ -v
```

## License

MIT (personal use). FPL data © Premier League.
