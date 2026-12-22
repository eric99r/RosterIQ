"""Season-specific ESPN fantasy eligibility for imported ESPN player IDs."""

import json
import logging
from datetime import UTC, datetime
from http.client import HTTPException
from urllib.request import Request, urlopen

from sqlalchemy import select

from app.nba.models import NbaPosition

SLOTS = ("PG", "SG", "SF", "PF", "C")
MAX_BYTES = 16 * 1024 * 1024


def parse_positions(raw: bytes) -> dict[str, str]:
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized ESPN position response")
    rows = json.loads(raw)
    if not isinstance(rows, list):
        raise ValueError("Invalid ESPN position response")
    result = {}
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) is not int:
            raise ValueError("Invalid ESPN player ID")
        key = str(row["id"])
        if key in seen:
            raise ValueError("Duplicate ESPN player ID")
        seen.add(key)
        slots = row.get("eligibleSlots", [])
        if not isinstance(slots, list) or any(type(slot) is not int for slot in slots):
            raise ValueError("Invalid ESPN fantasy slots")
        specific = [i for i in range(5) if i in slots]
        if not specific:
            continue
        # Default positions are one-based, fantasy roster slots are zero-based.
        primary = row.get("defaultPositionId")
        if type(primary) is not int or primary - 1 not in specific:
            continue
        specific.sort(key=lambda i: i != primary - 1)
        result[key] = "/".join(SLOTS[i] for i in specific)
    if not result:
        raise ValueError("No usable ESPN slots")
    return result


def fetch_positions(season: int):
    base = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons"
    url = f"{base}/{season + 1}/players?view=players_wl"
    request = Request(url, headers={"X-Fantasy-Filter": json.dumps({"players": {"limit": 5000}})})
    try:
        with urlopen(request, timeout=15) as response:
            raw = response.read(MAX_BYTES + 1)
            # The unfiltered endpoint defaults to a single 50-player page.
            positions = parse_positions(raw)
            if len(positions) < 100:
                raise ValueError("Incomplete ESPN player page")
            return positions
    except (OSError, ValueError, HTTPException) as error:
        logging.getLogger(__name__).warning("ESPN positions unavailable (%s)", type(error).__name__)
        return {}


def save_positions(session, season, players, positions):
    existing = {
        row.espn_id: row
        for row in session.scalars(select(NbaPosition).where(NbaPosition.season == season))
    }
    now = datetime.now(UTC)
    matched = set(players).intersection(positions)
    for player in matched:
        row = existing.get(player)
        if row is None:
            row = NbaPosition(espn_id=player, season=season)
            session.add(row)
        row.positions = positions[player]
        row.fetched_at = now
    session.flush()
    return len(matched)


def season_positions(session, season):
    return dict(
        session.execute(
            select(NbaPosition.espn_id, NbaPosition.positions).where(NbaPosition.season == season)
        ).all()
    )


def matches_position(actual, requested):
    if not requested:
        return True
    parts = set((actual or "").upper().replace("-", "/").split("/"))
    if parts.intersection({"PG", "SG"}):
        parts.add("G")
    if parts.intersection({"PF", "SF"}):
        parts.add("F")
    return requested.upper() in parts
