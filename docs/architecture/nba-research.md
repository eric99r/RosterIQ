# NBA ingestion and historical summaries

## Source decision — December 2, 2026

Use [SportsDataverse's NBA player box-score release](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_nba_player_boxscores),
published by [hoopR-nba-data](https://github.com/sportsdataverse/hoopR-nba-data)
from ESPN observations. Direct CSV downloads require no key or account. The
publisher [declares CC BY 4.0 for its data](https://github.com/sportsdataverse/hoopR-nba-data/blob/main/LICENSE.md).
Attribute SportsDataverse/hoopR and upstream ESPN; RosterIQ filters seasons,
normalizes fields, and computes summaries. This does not imply endorsement or
rights to team logos/player headshots, which are not imported.

Verified public release metadata includes `player_box_2024.csv` through
`player_box_2027.csv`; the current file was updated December 2 at 13:01:56 UTC.
Actual downloaded files validated in Linux:

| File | Internal season | Accepted records | Recorded dates |
| --- | --- | --- | --- |
| 2024 | 2023 (2023–24) | 34,867 | 2023-10-24 through 2024-06-17 |
| 2025 | 2024 (2024–25) | 35,091 | 2024-10-22 through 2025-06-22 |
| 2026 | 2025 (2025–26) | 34,680 | 2025-10-21 through 2026-06-13 |
| 2027 | 2026 (2026–27) | 8,205 | 2026-10-20 through 2026-12-01 |

The current sample includes 6,891 played records and 1,314 explicit DNP records.
These checks verify availability and schema, not agreement of every statistic
with official box scores. The historical file contained 161 rows outside regular
season/postseason; these were counted and excluded. No completeness SLA is assumed.
The 2025–26 file also contains anonymous athlete rows. Missing athlete IDs are
counted and excluded without name matching or invented identities; this season
has 203 total excluded rows across anonymous and unsupported-phase records.
The UI displays the successful import's exclusion count. A file containing only
excluded rows cannot replace previous data. Other invalid identities, duplicate
keys, conflicting participation and impossible numbers still fail the import.

Alternatives: direct NBA Stats timed out in a bounded request from this machine;
BALLDONTLIE game logs require paid access; BoxScore Lab's free downloads contain
player season totals but not the player-game records needed for recent windows.

## History and identities

`NBA_SEASON` is the season's **starting year**, default 2026. Allowed imports are
`max(2023, NBA_SEASON - 3)` through `NBA_SEASON`: 2023–24 onward today.
SportsDataverse filenames/rows use the **ending year**, so request internal 2023
from `player_box_2024.csv`. Both season and game dates are checked before writes.
Older athletes are not introduced by importing older career histories. Current
rookies with current source records are retained. Players without recorded games
are not inferred retired; this importer does not delete existing catalog entries.

ESPN IDs stay opaque strings in namespace `espn:nba`. Names never establish
identity matches. The importer populates the NBA catalog using exact ESPN IDs,
retaining existing catalog UUIDs and identity mappings on refresh. Team and
position follow the latest observation across imported seasons.

## Storage, refresh and arithmetic

Migration 0005 adds NBA athletes and player-game logs keyed by ESPN player/game
ID. Migration 0006 adds game schedules from the companion
[SportsDataverse NBA schedule release](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_nba_schedules).
Both files are validated and replaced in one transaction. Exact repeat imports
do not duplicate records; corrections replace old observations. A new snapshot
must retain previously final schedule game IDs and previously played game
coverage, unless a game is explicitly postponed or cancelled. Individual player
rows can still be corrected or removed. This guards against missing entire games
but cannot establish completeness within every game or on a first import.
Failed, empty or regressive downloads retain previous data and record a failed
import attempt.
The PostgreSQL advisory lock and process lock prevent overlapping imports; a
60-second cooldown limits repeated requests. Downloads cap player files at 40 MiB
and schedule files at 20 MiB and use
a 30-second socket timeout. There is no background queue or additional service.

`GET /api/v1/nba/status` exposes last successful refresh separately from latest
attempt, plus latest recorded game date. The successful run records a fetch time
and SHA-256 of both files. The publisher's data as-of time is unavailable from
the CSV contents. A successful fetch is not a guarantee
that the upstream publisher incorporated every recent game/correction.
`POST /api/v1/nba/refresh?season=2026` requires `X-RosterIQ-Refresh: 1`.

`GET /api/v1/nba/players` supports season, REG/POST, name search, position,
pagination, metric sorting, totals/averages, inclusive date bounds and last3/last5.
`GET /api/v1/nba/players/{espn_id}/games` returns logs and the same summary.
Date bounds are applied before selecting each player's recent played games.

NBA averages count only rows explicitly marked played. DNP and unknown
participation are excluded; season log views preserve those rows. Recent windows
show played records only. Missing numeric values remain null; a metric with any
missing selected observation has an unavailable total and average. A real zero
counts as zero. FG%, FT%, and 3P% use summed makes divided by summed attempts;
zero attempts yields null. Source reason strings sometimes appear on played rows,
so only explicit DNP rows display reasons. No absence implies injury, bye, or DNP.

NFL uses the same window arithmetic with its recorded-log denominator, since its
source does not prove appearances. Neither sport applies personal league scoring.
Schedule status is preserved as supplied, including final, postponed, cancelled,
scheduled, in-progress and unknown. Logs without matching schedule IDs expose
unknown status. Tracking metrics, projections and profile imports remain outside
this change.

## Local workflow and checks

Build with Docker Compose, migrate, and open `http://localhost:3000/#nba`.
Force refresh imports the selected season only; select each supported season for
the initial backfill. Production checks are performed in Linux containers:

```powershell
docker compose -p rosteriq-checks -f compose.test.yaml run --rm checks
docker compose -p rosteriq-checks -f compose.test.yaml down --volumes
```

Rebuild checks images when dependencies change; mount backend sources for fast
iterations, as described in `docs/TESTING.md`. Synthetic unit tests cover weighted
percentages, explicit DNP, missing/zero values, cutoff validation, corrections,
duplicate rejection, failure preservation and API filters. The full pipeline tests
SQLite, PostgreSQL and migration round trips. Live downloads stay out of tests.
