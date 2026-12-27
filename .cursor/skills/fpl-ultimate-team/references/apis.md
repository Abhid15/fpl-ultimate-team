# Official FPL API (primary)

Base: `https://fantasy.premierleague.com/api`

No auth for public endpoints. Call only from the Python tool. Cache is 6 hours, or 1 hour within 24 hours of the next deadline, under `fpl-team-creator/data/cache/`. Failed requests retry and then use a stale cache file when one exists. Writes are atomic. User-Agent is required.

| Endpoint | Use |
| --- | --- |
| `GET /bootstrap-static/` | Players, teams, events, prices, xG, status, news, price projections |
| `GET /fixtures/` | FDR, kickoff, blanks and doubles |
| `GET /element-summary/{id}/` | One player's history. Shortlists only, never all ~600 |
| `GET /event/{gw}/live/` | Live gameweek scores |
| `GET /entry/{id}/` | Manager summary (only the user's Team ID) |
| `GET /entry/{id}/event/{gw}/picks/` | That manager's 15 |
| `GET /entry/{id}/history/` | Past transfers counts, bank, chips played, and which half |
| `GET /entry/{id}/transfers/` | Purchase prices (`element_in_cost`) and moves already made |
| `GET /dream-team/{gw}/` | Official dream team. A check, not a template |

Never log other managers' entry URLs.

# Optional overlays

- **API-Football** (`API_FOOTBALL_KEY`): injuries. Season year comes from config (`api_football_season`), not a hardcoded default in the skill. Cached. Do not block a recommendation on it. FPL `status`, `news`, and `chance_of_playing_next_round` are the availability source the optimizer uses.
- **Firecrawl** (`FIRECRAWL_API_KEY`): `firecrawl-rules`. Do not block a recommendation if the scrape fails. The rules the solver uses are the API plus `references/rules.md`.

# Do not use

Understat, FBref, StatsBomb. No login, no submitting transfers.
