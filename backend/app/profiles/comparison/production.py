from collections import Counter, defaultdict
from datetime import timedelta

from sqlalchemy import func, select

from app.nba.models import NbaLog
from app.players.models import Sport
from app.profiles.historical.rules import category_result
from app.profiles.research.service import statistical_keys

WINDOW_DAYS = 30
MIN_GAMES = 3


def recent_samples(session, season, through, asset_ids, settings, source, *, anchor_ids=None):
    keys = statistical_keys(session, Sport.NBA, asset_ids)
    occurrences = Counter(keys.values())
    keys = {asset: key for asset, key in keys.items() if key and occurrences[key] == 1}
    filters = (
        NbaLog.season == season,
        NbaLog.espn_id.in_(keys.values()),
        NbaLog.season_type == "REG",
        NbaLog.did_not_play.is_(False),
    )
    latest = select(func.max(NbaLog.gameday)).where(*filters, NbaLog.gameday <= through)
    if anchor_ids is not None:
        # Paging through free agents must not move the league's observation window.
        latest = latest.where(NbaLog.espn_id.in_([keys[i] for i in anchor_ids if i in keys]))
    through = session.scalar(latest)
    if through is None:
        return None, None, {}
    start = through - timedelta(days=WINDOW_DAYS - 1)
    rows = defaultdict(list)
    for key, stats in session.execute(
        select(NbaLog.espn_id, NbaLog.stats).where(*filters, NbaLog.gameday.between(start, through))
    ):
        rows[key].append((None, stats))
    samples = {
        asset: (
            len(rows[key]),
            {
                item["key"]: item
                for item in category_result(rows[key], settings, Sport.NBA, source)["categories"]
            },
        )
        for asset, key in keys.items()
        if len(rows[key]) >= MIN_GAMES
    }
    return start, through, samples
