"""NBA Stats fantasy scoring. Profile scoring is a separate concern."""

WEIGHTS = {
    "points": 10,
    "rebounds": 12,
    "assists": 15,
    "steals": 30,
    "blocks": 30,
    "turnovers": -10,
}


def fantasy_points(stats):
    if any(stats.get(key) is None for key in WEIGHTS):
        return None
    return sum(stats[key] * weight for key, weight in WEIGHTS.items()) / 10
