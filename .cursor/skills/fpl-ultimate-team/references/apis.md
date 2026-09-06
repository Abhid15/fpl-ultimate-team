# Official FPL API (primary)

Base: `https://fantasy.premierleague.com/api`

No auth for public endpoints. Call only from the Python tool (CORS blocks browsers). Cache 6–12 hours under `fpl-team-creator/data/cache/`. User-Agent required.

| Endpoint | Use |
| --- | --- |
| `GET /bootstrap-static/` | Players, teams, events, prices, xG, form, status |
| `GET /fixtures/` | FDR and schedule |
| `GET /element-summary/{id}/` | One player's history + upcoming fixtures — **only for shortlists**, never all ~600 |
| `GET /event/{gw}/live/` | Live GW scores |
| `GET /entry/{id}/` | Manager summary (only the user's Team ID) |
| `GET /entry/{id}/event/{gw}/picks/` | That manager's 15 |
| `GET /entry/{id}/history/` | Chips played |
| `GET /dream-team/{gw}/` | Official GW dream team (sanity check, do not copy) |

Never log or cache other managers' entry URLs discovered via sitemap.

# Optional overlays

- **API-Football** (`API_FOOTBALL_KEY`): injuries/lineups, league 39, season 2026. Free cap 100 req/day. Cached 12h as `api-football-injuries.json`.
- **football-data.org**: not wired in v1 (no player stats on free tier). FDR comes from FPL fixtures.
- **Firecrawl** (`FIRECRAWL_API_KEY`): `python -m fpl_team_creator firecrawl-rules`. If `/en/` is in maintenance, still scrape `/help` and premierleague.com news. Do not block recommendations on scrape failure.

# Do not use in v1

Understat, FBref, StatsBomb Open Data (no live API / ToS).
