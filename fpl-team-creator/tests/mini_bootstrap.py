"""Tiny bootstrap-static stand-in so tests never read data/cache or the network."""


def mini_bootstrap() -> dict:
    events = []
    for index in range(1, 39):
        events.append(
            {
                "id": index,
                "name": f"Gameweek {index}",
                "is_current": index == 14,
                "is_next": index == 15,
                "finished": index < 14,
                "deadline_time": "2026-12-12T13:30:00Z",
            }
        )
    return {
        "events": events,
        "teams": [
            {
                "id": index,
                "short_name": f"T{index}",
                "strength_attack_home": 0,
                "strength_attack_away": 0,
                "strength_defence_home": 0,
                "strength_defence_away": 0,
                "strength_overall_home": 3,
                "strength_overall_away": 3,
            }
            for index in range(1, 21)
        ],
        "elements": [],
        "element_types": [
            {"id": 1, "squad_select": 2},
            {"id": 2, "squad_select": 5},
            {"id": 3, "squad_select": 5},
            {"id": 4, "squad_select": 3},
        ],
        "game_settings": {
            "squad_total_spend": 1000,
            "squad_team_limit": 3,
            "transfers_sell_on_fee": 0.5,
            "max_extra_free_transfers": 4,
        },
        "game_config": {
            "settings": {"static_content_url": "https://fantasy.premierleague.com/static/2026_27/"},
            "scoring": {
                "goals_scored": {"GKP": 10, "DEF": 6, "MID": 5, "FWD": 4},
                "clean_sheets": {"GKP": 4, "DEF": 4, "MID": 1, "FWD": 0},
                "defensive_contribution": {"GKP": 0, "DEF": 2, "MID": 2, "FWD": 2},
            },
        },
        "chips": [
            {"name": "wildcard", "start_event": 2, "stop_event": 19},
            {"name": "wildcard", "start_event": 20, "stop_event": 38},
        ],
    }
