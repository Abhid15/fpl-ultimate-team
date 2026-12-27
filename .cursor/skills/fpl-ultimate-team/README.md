# FPL Ultimate Team — setup

Cursor skill plus a local Python optimizer for Fantasy Premier League. It does not log in and it does not submit transfers. The agent playbook is [SKILL.md](SKILL.md). This file is how to install and run the CLI.

## Install

Python 3.9+. From `fpl-team-creator/`:

```text
pip install -e .
```

That install includes Jinja2, which the HTML report needs.

`pip install -r requirements.txt` also works. PuLP is pinned to `>=2.8,<4` because 4.x dropped the bundled CBC solver and the old `LpVariable(..., cat=)` constructor. The code still calls `add_variable` on 4.x if that is what is installed and a solver is present.

The package is a `src` layout. Either install it, or run:

```text
python .cursor/skills/fpl-ultimate-team/scripts/run_cli.py recommend --squad examples/squad.example.json --mode transfers --horizon 3 --quiet-text
```

`run_cli.py` adds `src` to `PYTHONPATH` using `os.pathsep` and sets `PYTHONIOENCODING=utf-8`.

## Squad file

Copy `examples/squad.example.json` to `examples/squad.working.json` (gitignored).

| Field | Meaning |
| --- | --- |
| `bank` | Tenths of a million. `15` = £1.5m. `£0.8m` is accepted on the CLI |
| `free_transfers` | 0–5. Confirm this. `--team-id` infers it from public history |
| `hits_willing` | Extra hits allowed. **0 by default.** Each hit costs −4 |
| `chips` | Which chips you still have this half. `half` is `first` or `second` |
| `players[].name` / `team` | FPL web name and club short when two names collide |

CLI overrides: `--free-transfers`, `--bank`, `--hits`, `--chips wildcard,free_hit`.

## Commands

| Command | Purpose |
| --- | --- |
| `refresh` | Reload bootstrap and fixtures |
| `config` | Print the rules the solver will use. `--config` must exist or the command errors |
| `recommend` | Squad, lineup, captain. Rewrites `reports/latest.html` |
| `chips` | Blanks, doubles, and a chip week over the next gameweeks |
| `parse-names` | Match names to FPL ids |
| `firecrawl-rules` | Optional scrape. Needs `FIRECRAWL_API_KEY` |

`recommend` flags worth knowing: `--squad`, `--team-id`, `--mode` (`transfers`, `wildcard`, `free_hit`, `bench_boost`, `triple_captain`, `fresh`), `--horizon` (1–8; Free Hit forces 1, Wildcard at least 6), `--profile`, `--json`, `--quiet-text`, `--no-html`, `--save-report`.

Open `fpl-team-creator/reports/latest.html` after `recommend`. It is overwritten every run. `--save-report` also writes `reports/saved/`.

## Environment

Copy `fpl-team-creator/.env.example`. Keys stay in the environment.

| Variable | Purpose |
| --- | --- |
| `FIRECRAWL_API_KEY` | Optional rules scrape |
| `API_FOOTBALL_KEY` | Optional injury overlay |
| `FPL_SEASON_CONFIG` | Path to a season override JSON |

## Tests

```text
cd fpl-team-creator
python -m pytest tests/ -q
```

Tests use a small in-memory bootstrap. They do not read `data/cache` and they do not call the network.

## Not in scope

Login, submitting transfers, Understat/FBref, Draft, other managers' private data.

## Further reading

- [SKILL.md](SKILL.md) — what the agent should do
- [references/rules.md](references/rules.md) — squad, chips, scoring
- [references/strategy.md](references/strategy.md) — how to read the solver
- [references/apis.md](references/apis.md) — endpoints
