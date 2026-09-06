# FPL rules (solver + validator)

**Source of truth:** live FPL `bootstrap-static` API, loaded at CLI startup via `python -m fpl_team_creator config`.

Run `refresh` before a new season. Override only what the API does not expose in `config/season.json` (see `config/season.example.json`).

## Auto-detected from API

| Setting | API field |
|---------|-----------|
| Season label | `game_config.settings.static_content_url` |
| Total gameweeks | `events` count |
| Squad size / club limit / budget | `game_settings.squad_*` |
| Max banked transfers | `1 + max_extra_free_transfers` |
| Selling fee (half profit) | `transfers_sell_on_fee` |
| Position squad counts | `element_types[].squad_select` |
| Goal / clean-sheet / DefCon points | `game_config.scoring` |
| Chip half split | first `wildcard` chip `stop_event` |

## Squad (typical — verify with `config` command)

- Budget: £100.0m (`now_cost` in tenths of a million; £100.0m = `1000`)
- 15 players: 2 GK, 5 DEF, 5 MID, 3 FWD
- Max **3** per club
- Starting XI: 1 GK, ≥3 DEF, ≥2 MID, ≥1 FWD

## Transfers and prices

- 1 free transfer per GW, banked up to **max banked** (from API)
- Extra transfers: **−hit_cost** points (default 4; override in config)
- Selling price: `purchase_cost + floor(profit × sell_fee_fraction)` when price rose

## Chips

- Two sets per season; first-half chips expire after `chip_half_last_gw` (from API)
- One chip per GW: Wildcard, Free Hit, Bench Boost, Triple Captain

## Manual overrides (`config/season.json`)

Use when rules change mid-season or API lags:

```json
{
  "hit_cost": 4,
  "transfer_hurdle": 1.5,
  "defcon": { "enabled": true, "threshold_def": 10, "threshold_mid_fwd": 12 },
  "api_football_season": 2026
}
```

Env: `FPL_SEASON_CONFIG=/path/to/season.json`  
CLI: `python -m fpl_team_creator recommend --config path/to/season.json ...`

## Scoring overrides

Goal, CS, and DefCon **point values** come from the API each refresh. DefCon **thresholds** (10 DEF / 12 MID-FWD CBIT) are in config until FPL exposes them in bootstrap.
