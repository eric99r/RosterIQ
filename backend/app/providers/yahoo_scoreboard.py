"""Read the saved manager's weekly NBA category matchup from Yahoo."""

import re
from datetime import UTC, date, datetime

from app.nba.schedule import EASTERN
from app.profiles.historical.rules import YAHOO_NBA, nba_metric
from app.profiles.scoreboard_schemas import Scoreboard, ScoreboardTeam
from app.providers.yahoo import YahooError
from app.providers.yahoo_league import (
    TEAM_KEY,
    collection,
    integer,
    league_metadata,
    require,
    required,
    value,
)

COUNT_IDS = ("10", "12", "15", "16", "17", "18", "19")
SHOOTING_IDS = {
    "5": ("4", "3", "9004003"),
    "8": ("7", "6", "9007006"),
}
SCORED = {YAHOO_NBA[key] for key in (*COUNT_IDS, *SHOOTING_IDS)}
MODES = {"head": "categories", "headone": "one_win"}
PHASES = {"preevent": "scheduled", "midevent": "in_progress", "postevent": "final"}


def standard_categories(settings):
    observed = {
        nba_metric(category.key, "yahoo"): category.direction
        for category in settings.categories or []
    }
    expected = {key: "lower" if key == "turnovers" else "higher" for key in SCORED}
    return (
        settings.scoring_format == "categories"
        and len(settings.categories or []) == len(expected)
        and observed == expected
    )


def stats_map(team, week):
    node = team.find("team_stats")
    if node is None:
        return {}
    require(value(node, "coverage_type") in (None, "week"))
    require(value(node, "week") in (None, str(week)))
    items = {}
    for row in node.findall("stats/stat"):
        stat = value(row, "stat_id")
        if stat is not None:
            require(stat not in items)
            items[stat] = value(row, "value")
    return items


def paired_shots(stats, make_id, attempt_id, compound_id):
    makes = integer(stats.get(make_id))
    attempts = integer(stats.get(attempt_id))
    if makes is None or attempts is None:
        compound = stats.get(compound_id) or ""
        match = re.fullmatch(r"([0-9]{1,7})\s*/\s*([0-9]{1,7})", compound)
        if match:
            parsed_makes, parsed_attempts = map(int, match.groups())
            if makes not in (None, parsed_makes) or attempts not in (None, parsed_attempts):
                return None
            makes, attempts = parsed_makes, parsed_attempts
    if makes is not None and attempts is not None and 0 <= makes <= attempts:
        return makes, attempts
    return None


def reported_rate(raw):
    if raw is None or not re.fullmatch(r"(?:[0-9]{1,3}(?:\.[0-9]+)?|\.[0-9]+)%?", raw):
        return None
    percent = float(raw[:-1]) if raw.endswith("%") else 100 * float(raw)
    return percent if 0 <= percent <= 100 else None


def scoreboard_team(team, week):
    stats = stats_map(team, week)
    totals, rates = {}, {}
    for stat in COUNT_IDS:
        count = integer(stats.get(stat))
        if count is not None:
            totals[YAHOO_NBA[stat]] = count
    for stat, fields in SHOOTING_IDS.items():
        key = YAHOO_NBA[stat]
        shots = paired_shots(stats, *fields)
        if shots is not None:
            totals[key], totals[f"{key}_attempts"] = shots
        percent = reported_rate(stats.get(stat))
        if percent is not None:
            rates[key] = percent
    name = required(team, "name")
    require(len(name) <= 150)
    return ScoreboardTeam(name=name, totals=totals, reported_rates=rates)


def result(row, own, opponent):
    if value(row, "is_tied") == "1":
        return "tie"
    winner = value(row, "winner_team_key")
    if winner is not None:
        require(winner in (own, opponent))
        return "win" if winner == own else "loss"
    return None


def category_results(matchup, own, opponent):
    outcomes = {}
    for row in matchup.findall("stat_winners/stat_winner"):
        metric = YAHOO_NBA.get(value(row, "stat_id"))
        if metric not in SCORED:
            continue
        outcome = result(row, own, opponent)
        if outcome is not None:
            require(metric not in outcomes)
            outcomes[metric] = outcome
    return outcomes


def scoreboard(get, selection, week) -> tuple[Scoreboard, str | None]:
    league_key, team_key = selection.league_key, selection.team_key
    suffix = f";week={week}" if week is not None else ""
    root = get(f"league/{league_key}/scoreboard{suffix}")
    league = league_metadata(root, league_key, selection.season)
    mode = MODES.get(value(league, "scoring_type"))
    if mode is None:
        raise YahooError("Yahoo did not report a supported head-to-head category format", 422)
    node = league.find("scoreboard")
    require(node is not None)
    matchups = collection(node, "matchups", "matchup")
    displayed = integer(value(node, "week"))
    if displayed is None and matchups:
        weeks = {integer(value(matchup, "week")) for matchup in matchups}
        require(len(weeks) == 1)
        displayed = next(iter(weeks))
    require(displayed is not None and 1 <= displayed <= 60)
    require(week is None or displayed == week)
    own_matches = []
    for matchup in matchups:
        require(value(matchup, "week") in (None, str(displayed)))
        teams = collection(matchup, "teams", "team")
        keys = [required(team, "team_key") for team in teams]
        require(
            all(re.fullmatch(TEAM_KEY, key) and key.startswith(f"{league_key}.t.") for key in keys)
        )
        require(len(keys) == len(set(keys)) and len(keys) <= 2)
        if team_key in keys:
            own_matches.append((matchup, dict(zip(keys, teams, strict=True))))
    require(len(own_matches) <= 1)
    page = Scoreboard(
        season=selection.season,
        week=displayed,
        observed_at=datetime.now(UTC),
        mode=mode,
        status="no_matchup",
        category_results={},
    )
    if not own_matches or len(own_matches[0][1]) < 2:
        return page, None

    matchup, teams = own_matches[0]
    opponent = next(key for key in teams if key != team_key)
    try:
        start = date.fromisoformat(required(matchup, "week_start"))
        end = date.fromisoformat(required(matchup, "week_end"))
    except ValueError:
        raise YahooError("Yahoo returned invalid matchup dates") from None
    require(start <= end)
    page.starts_on, page.ends_on = start, end
    page.status = PHASES.get(value(matchup, "status"), "unknown")
    page.before_start = (
        page.status == "scheduled" and start > page.observed_at.astimezone(EASTERN).date()
    )
    page.own = scoreboard_team(teams[team_key], displayed)
    page.opponent = scoreboard_team(teams[opponent], displayed)
    page.category_results = category_results(matchup, team_key, opponent)
    if page.status == "final":
        page.final_result = result(matchup, team_key, opponent)
    return page, opponent
