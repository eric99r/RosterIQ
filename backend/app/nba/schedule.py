"""Public hoopR schedule snapshots; retain source status rather than guessing from scores."""

import csv
import io
from datetime import UTC, date, datetime
from urllib.request import urlopen
from zoneinfo import ZoneInfo

MAX_BYTES = 20 * 1024 * 1024
URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_schedules"
EASTERN = ZoneInfo("America/New_York")


def fetch_schedule(season):
    with urlopen(f"{URL}/nba_schedule_{season + 1}.csv", timeout=30) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Schedule too large")
    return raw


def verified_tipoff(row, gameday):
    if (row.get("time_valid") or "").strip().lower() != "true":
        return None
    try:
        tipoff = datetime.fromisoformat(row.get("start_date") or "")
    except ValueError:
        return None
    # The source uses Eastern calendar dates, including games after midnight UTC.
    if tipoff.tzinfo is None or tipoff.astimezone(EASTERN).date() != gameday:
        return None
    return tipoff.astimezone(UTC)


def normalize_schedule(raw, season):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    required = {
        "game_id",
        "game_date",
        "season",
        "season_type",
        "home_abbreviation",
        "away_abbreviation",
        "status_type_name",
        "status_type_completed",
    }
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("Unexpected NBA schedule schema")
    games, keys = [], set()
    for row in reader:
        if int(row["season"]) != season + 1:
            raise ValueError("Unexpected schedule season")
        if row["season_type"] not in ("2", "3"):
            continue
        key = row["game_id"]
        if not key or key in keys:
            raise ValueError("Missing or duplicate schedule game")
        keys.add(key)
        gameday = date.fromisoformat(row["game_date"][:10])
        if not date(season, 7, 1) <= gameday < date(season + 1, 7, 1):
            raise ValueError("Schedule date outside season")
        raw_status = row["status_type_name"]
        status = {
            "STATUS_FINAL": "final",
            "STATUS_SCHEDULED": "scheduled",
            "STATUS_IN_PROGRESS": "in_progress",
            "STATUS_HALFTIME": "in_progress",
            "STATUS_POSTPONED": "postponed",
            "STATUS_CANCELED": "cancelled",
            "STATUS_CANCELLED": "cancelled",
        }.get(raw_status, "unknown")
        # Completion alone is insufficient: cancelled games may also be marked completed.
        if status == "final" and row["status_type_completed"].lower() != "true":
            raise ValueError("Conflicting NBA completion status")
        home, away = row["home_abbreviation"].strip(), row["away_abbreviation"].strip()
        # NBA Cup fixtures can legitimately list TBD versus TBD before qualification.
        placeholder = home == away == "TBD" and status == "scheduled"
        if not home or not away or (home == away and not placeholder):
            raise ValueError("Invalid NBA schedule teams")
        games.append(
            dict(
                game_id=key,
                season=season,
                season_type="REG" if row["season_type"] == "2" else "POST",
                gameday=gameday,
                starts_at=verified_tipoff(row, gameday),
                home_team=home,
                away_team=away,
                status=status,
                source_status=raw_status,
            )
        )
    if not games:
        raise ValueError("Empty schedule cannot replace existing data")
    return games
