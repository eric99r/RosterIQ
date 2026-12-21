# Statistical source decision — RIQ-04

Reviewed November 30, 2026. This is an ingestion contract and access decision,
not a claim that statistical ingestion is already implemented. Fixtures live in
`backend/tests/fixtures/sources/`. Ordinary tests must never fetch these providers.

## Decision

Use **nflverse** for the NFL historical baseline: weekly player statistics and
schedules first, play-by-play and snap counts as separate coverage-aware datasets.
Four public CSV endpoints returned readable records in bounded live probes on the
review date. This validates schema/access for the sampled files, not every season
or every player's coverage. No subscription or key was used.

**December 2 update: select SportsDataverse/hoopR public NBA player box-score
CSV releases**, sourced from ESPN, for the free baseline. The user requested a
verified free source first. Current and cutoff-season files downloaded and passed
normalization in Linux without credentials. See [NBA ingestion](../architecture/nba-research.md)
for evidence, season mapping, participation semantics, attribution and limitations.
BALLDONTLIE remains an unselected paid alternative; no subscription was created.

## Candidate comparison

| Candidate | IDs / history | Coverage and refresh | Cost / decision |
| --- | --- | --- | --- |
| nflverse weekly player stats | GSIS-style string `player_id`; season/type/week and `game_id`; loader accepts 1999 onward | Passing/rushing/receiving plus additional fields; sample 2025 file read successfully | Public download; selected baseline [1][2] |
| nflverse play-by-play | `(game_id, play_id)` and role-specific player IDs | Opportunity and team-denominator inputs; separate aggregation work, not a replacement for official weekly summaries | Public download; optional enrichment [3] |
| nflverse/PFR snaps | `pfr_player_id`, game IDs; documented 2012 onward | Offensive/defensive/special-teams counts and percentages; requires a verified PFR-to-GSIS crosswalk | Public download; separate coverage/provenance [4] |
| nflverse/nfldata schedule | String `game_id`, season/type/week, teams/date/scores | Historical and future games; sampled file begins in 1999, earliest comprehensive coverage not independently audited | Selected schedule companion [5] |
| NBA stats via `nba_api` | NBA player/game IDs; season parameters, actual field history varies | Game-log counts and minutes; game logs are not a complete future schedule or DNP ledger. Client docs have old validation dates | No client subscription; operational access, history, correction cadence and data rights not established for deployment [6] |
| NBA live scoreboard via `nba_api` | NBA game/team IDs | Current scoreboard only; not proof of historical logs or full-season schedule coverage | Not selected as a standalone research source [7] |
| BALLDONTLIE | Own player/game IDs; advertises 1946-current, individual fields vary | Games, player game stats; documented realtime updates, best-effort delivery | API key required. Games/players free; game-player stats require ALL-STAR ($9.99/month reviewed) or above. No live authenticated validation [8] |
| Sleeper catalog/league API | Sleeper IDs | Identity/roster context, not the selected historical NBA/NFL box-score contract | Existing catalog retained; documented non-commercial read-only use [9] |

## Refresh, corrections, and permission boundaries

nflverse documents overnight player/PBP updates after game days, additional game-day
updates, a Thursday correction refresh, five-minute schedule updates, and four
daily snap refreshes. Participation from 2023 onward arrives after the postseason,
so it cannot supply current-season routes. These are upstream schedules, not our
SLAs. Re-fetch recently completed weeks and upsert corrections by stable keys;
retain source and fetch timestamps. [10]

The nflverse-data repository declares CC BY 4.0. Attribute nflverse and upstream
dataset contributors, link the license, and identify transformations. The schedule
is maintained separately by nfldata/Lee Sharpe; do not treat a repository license
as blanket clearance of third-party names, imagery, or every upstream dataset.
The baseline uses statistical fields, not logos or headshots. [11][5]

BALLDONTLIE terms permit analytics apps and their supporting backend, with restrictions
on substitute data-feed resale and credential sharing. Recheck the subscribed plan
and terms before deployment; subscription access does not expand endpoint coverage.
Its terms describe best-effort data with possible corrections. Re-fetch/upsert final
games instead of assuming final means immutable. No guaranteed correction latency
was established. [12]

`nba_api` is client software, not a grant of NBA data rights. NBA data use remains
subject to the provider's terms. [13]

## Concrete downstream contracts

**NFL (#11):** preserve `player_id` as an opaque string; never cast `00-...` IDs.
Use `(source, player_id, season, season_type, week)` for weekly uniqueness and retain
`game_id` when supplied. Schedule uses `(source, game_id)`, play-by-play adds
`play_id`, snaps use their own provider player ID. Reject duplicate/conflicting keys
within a snapshot; do not join PFR and GSIS by name. Fields in fixtures are exact
CSV field names. CSV blank strings become missing values during normalization;
they must not become numeric zero. Explicitly distinguish passing attempts, carries,
targets, receptions, and team denominators. Team/DST aggregates require a separately
verified team-stat contract; individual defensive-player stats are not D/ST scores.

**NBA (#10), selected December 2:** SportsDataverse CSV rows retain exact ESPN
athlete/game IDs, ending-year season, date, phase, team/opponent, minutes, core
counts, shooting makes/attempts and explicit starter/DNP flags. RosterIQ translates
the season to its starting year. Blank statistics/participation remain unknown;
anonymous athlete rows are counted and excluded. Do not infer DNP from missing
rows or use reason text to override participation flags. The companion
SportsDataverse NBA schedule CSV supplies future fixtures and explicit game status
using the same ESPN game IDs. The older BALLDONTLIE JSON
fixtures are retained as explicitly synthetic candidate examples, not the selected
live ingestion contract. See the [verified source notes](../architecture/nba-research.md).

## Coverage gates

| Metric/domain | MVP 2 status |
| --- | --- |
| NFL weekly passing/rushing/receiving and basic opportunity | Supported by sampled baseline; validate each imported season |
| NFL snaps | Supported separately; crosswalk and upstream completeness required |
| NFL current-season routes/participation | Unavailable in selected in-season baseline; postseason participation is delayed |
| NBA core logs | SportsDataverse public CSV selected; bounded live downloads verified December 2 |
| NBA future schedule | Separate feed still needed; box scores only cover recorded games |
| NBA starts and DNP reasons | Preserve explicit flags; absent flags remain unknown; reason only shown for explicit DNP |
| Tracking, touches, potential assists, route-derived metrics | Requires separately verified endpoint/tier; outside baseline |
| Injuries | Separate dated feed required; historical NFL loader exists but current-season availability is not verified here [14] |
| Ownership percentages and league availability | Not supplied by these statistical contracts; provider/league-specific MVP 3 work |
| Projections and proprietary rankings | Not part of this baseline |

## Evidence and fixtures

`nfl_stats.json`, `nfl_schedule.json`, `nfl_snaps.json`, and `nfl_pbp.json` contain
two actual public rows each, reduced to relevant columns; source URLs, review date,
and attribution are embedded. CSV strings are preserved to test normalization later.
Names/headshots and unrelated columns were omitted. Full-season completeness and
current-season availability were not inferred from these samples.

`nba_stats_synthetic.json` and `nba_schedule_synthetic.json` contain invented values
with explicit synthetic markers based on the documented JSON shape. No NBA live
success is claimed. These are representative contract fixtures, not performance data.

## Sources

1. [nflverse data repository](https://github.com/nflverse/nflverse-data)
2. [Player-stat loader and history range](https://raw.githubusercontent.com/nflverse/nflreadr/main/R/load_stats.R)
3. [Play-by-play release](https://github.com/nflverse/nflverse-data/releases/tag/pbp)
4. [Snap-count loader](https://raw.githubusercontent.com/nflverse/nflreadr/main/R/load_snap_counts.R)
5. [Schedule loader](https://raw.githubusercontent.com/nflverse/nflreadr/main/R/load_schedules.R) and [nfldata attribution](https://github.com/nflverse/nfldata)
6. [PlayerGameLog client contract](https://github.com/swar/nba_api/blob/master/docs/nba_api/stats/endpoints/playergamelog.md)
7. [Live scoreboard contract](https://github.com/swar/nba_api/blob/master/docs/nba_api/live/endpoints/scoreboard.md)
8. [BALLDONTLIE NBA documentation and tiers](https://docs.balldontlie.io/)
9. [Sleeper documentation](https://docs.sleeper.com/)
10. [nflverse update schedule](https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html)
11. [nflverse-data CC BY 4.0 license](https://github.com/nflverse/nflverse-data/blob/main/LICENSE.md)
12. [BALLDONTLIE terms](https://www.balldontlie.io/terms)
13. [NBA terms](https://www.nba.com/termsofuse)
14. [Historical injury loader](https://raw.githubusercontent.com/nflverse/nflreadr/main/R/load_injuries.R)
