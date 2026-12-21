# NFL research baseline

RIQ-11 implements player-stat and schedule ingestion, team-game opportunity counts,
historical shares, and the research UI with manual refresh. Individual fantasy
research covers offensive positions and kickers; team defense has its own adapter.

## Storage and identity

`nfl_games` stores source game identity, date, teams, scores, season and phase.
`nfl_logs` stores one GSIS athlete observation per game, with an additional unique
season/phase/week constraint. `nfl_athletes` references a provider identity. Existing
catalog UUIDs are preserved. Exact Sleeper GSIS IDs or a unique nflverse ESPN-to-GSIS
crosswalk can link to an existing canonical asset. Ambiguous, missing or conflicting
evidence remains unresolved; names never establish a match. Research observations
are available even when no verified catalog link exists.
Established resolved GSIS links remain authoritative during refresh. Additional
crosswalk evidence is used only for unresolved source identities; resolving duplicate
catalog anchors remains a separate reviewed identity operation.

The typed identity/schedule columns enforce relationships in PostgreSQL. A small,
validated JSON metric set preserves source field names and explicit nulls without
creating dozens of mostly unused columns. Counts reject negative/fractional values;
yardage and PPR may be negative. Nonfinite numbers and conflicting source keys fail
the whole import. Anonymous source rows are excluded with visible counts.

Season totals currently aggregate bounded season observations in Python, keeping
SQLite/PostgreSQL semantics identical. This is deliberately simple for the learning
project; database-side aggregation is the next optimization if measured query cost
requires it. Totals are null when any contributing value is missing, rather than
silently returning an incomplete sum. Counted logs are not asserted to be all games
played. Regular/postseason totals remain separate. Rates and percentages are not
summed. PPR comes from nflverse rather than a custom scoring formula.

Migration 0009 stores team attempts, carries and targets by exact game and
franchise code in `nfl_team_opportunities`. The source is the
[nflverse weekly team-stat release](https://nflreadr.nflverse.com/reference/load_team_stats.html).
Each row references the successful weekly-stat import run. Player and team
observations are replaced together; a separate D/ST refresh cannot change the
offensive denominators. LA and LAR identify the same Rams franchise.
The combined hash identifies downloaded content from a single application refresh;
upstream files may be published at different times.

The player list and game-log summary expose `opportunity_shares` with pass-attempt,
carry and target shares. Each uses 100 × summed player counts / summed matching
team counts across the selected recorded games; trades use the team from each log.
Missing team/player counts and inconsistent pairs (player count above team count)
make the aggregate unavailable. Zero team counts contribute zero to both sums;
an aggregate with no denominator is unavailable. Each metric reports valid and
expected logs, missing inputs, inconsistent records and zero-team counts. The game
log response includes the exact team counts and import run ID. Sort the player
list by `pass_attempt_share`, `carry_share` or `target_share` in either direction;
shares use the same weighted formula for totals and averages.

## Refresh lifecycle

The FastAPI synchronous endpoint runs in its worker threadpool, like a blocking
service method in Java. This keeps deployment within the modular monolith, without
Redis, queues, scheduler, or a worker service. One process lock and a PostgreSQL
transaction advisory lock prevent concurrent refreshes across workers. The lock is
released when its transaction closes, including process failure. A per-season
60-second cooldown avoids accidental repeated downloads.

A durable import attempt is committed before network I/O. Stats and schedules are
downloaded afresh with bounded sizes and socket timeouts. Identity catalogs are cached
for 24 hours in a Docker volume. Snapshot hashing covers player stats, team stats, schedule and the
effective crosswalk. Metadata is committed separately, then the selected season's
logs are replaced in the same transaction as the success status. Readers see the
previous or new snapshot; failures roll back data and separately record a sanitized
failure. Existing unrelated seasons and catalog records are retained.
Previously recorded player games and team-game pairs must remain present on refresh.
Team rows must validate against the schedule and include both opponents. Missing
new team games remain explicit gaps in player-share evidence.

Nginx permits a 180-second response window. A disconnected browser does not cancel
the server operation: revisit the page to inspect import history. There is no durable
background job; a killed process leaves a running attempt which the history API
eventually labels interrupted. Last successful refresh, fetch time, latest game date,
and most recent attempt are different facts. A fresh download is not a guarantee of
up-to-the-minute source coverage or changed statistics.

The refresh endpoint requires an application header to prevent cross-origin form
submissions; this is not authentication. Compose binds ports to localhost. Public
deployment needs authentication/authorization and appropriate abuse controls.

## Coverage and verification

The initial live 2026 file contained 12,373 rows: 12,361 identifiable logs across
1,873 source athletes, with 12 anonymous rows excluded. The schedule contained 272
games; this includes future games, not 272 completed games. Latest recorded game
date was November 29, 2026. This is observed coverage, not a completeness guarantee.

December 21, 2026 UTC verification after migration 0009 and a fresh four-season
backfill found complete exact team-game joins for all of these fantasy-position
player logs. All team rows contained attempts, carries and targets; no observed
player numerator exceeded its matching team count.

| Season | Imported team-game rows | Matched fantasy-position player logs |
| --- | ---: | ---: |
| 2023 | 570 | 6,751 |
| 2024 | 570 | 6,795 |
| 2025 | 570 | 6,969 |
| 2026 | 444 | 5,494 |

These are snapshots of available source observations. The current-season counts
will grow as additional games are published.

Fixtures and mocked downloads exercise corrections, repeat imports, missing values,
failures after deletion, exact-ID linking, scope/filter validation, cooldowns and
locking. PostgreSQL migration testing upgrades populated catalog/history tables,
inserts stats, downgrades/re-upgrades, and verifies prior data survives. React tests
exercise refresh success/failure, timestamp preservation, filtering and game logs.
Chromium checks cover the local API, navigation, populated/empty views, modal logs,
refresh failure and mobile overflow. Routine CI makes no provider calls.

Remaining source gaps include explicit individual DNP/bye/partial-appearance
reasons, current-season routes, and personalized fantasy scoring. The weekly feed
preserves recorded observations and null metrics; an absent player game cannot
establish a bye or DNP. The schedule context reports a team bye only when that
team has a complete 17-game regular-season schedule over the 18-week calendar.
For athletes this is the last observed team's bye, with no inferred player
participation. Team D/ST has a separate verified schedule/box-score adapter.
