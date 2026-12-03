# NFL research baseline

This implements the player-stat/game-log portion of RIQ-11, plus the requested
research UI and manual refresh. RIQ-11 remains open for team denominators and fuller
participation/coverage handling. No frontend profile integration or fantasy-account
actions are introduced.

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

## Refresh lifecycle

The FastAPI synchronous endpoint runs in its worker threadpool, like a blocking
service method in Java. This keeps deployment within the modular monolith, without
Redis, queues, scheduler, or a worker service. One process lock and a PostgreSQL
transaction advisory lock prevent concurrent refreshes across workers. The lock is
released when its transaction closes, including process failure. A per-season
60-second cooldown avoids accidental repeated downloads.

A durable import attempt is committed before network I/O. Stats and schedules are
downloaded afresh with bounded sizes and socket timeouts. Identity catalogs are cached
for 24 hours in a Docker volume. Snapshot hashing covers stats, schedule and the
effective crosswalk. Metadata is committed separately, then the selected season's
logs are replaced in the same transaction as the success status. Readers see the
previous or new snapshot; failures roll back data and separately record a sanitized
failure. Existing unrelated seasons and catalog records are retained.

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

Fixtures and mocked downloads exercise corrections, repeat imports, missing values,
failures after deletion, exact-ID linking, scope/filter validation, cooldowns and
locking. PostgreSQL migration testing upgrades populated catalog/history tables,
inserts stats, downgrades/re-upgrades, and verifies prior data survives. React tests
exercise refresh success/failure, timestamp preservation, filtering and game logs.
Chromium checks cover the local API, navigation, populated/empty views, modal logs,
refresh failure and mobile overflow. Routine CI makes no provider calls.

Remaining source gaps: explicit DNP/bye/partial-appearance reasons, team-denominator
snapshots, team D/ST statistics, current-season routes, and personalized fantasy
scoring. Do not infer any of these from missing/zero box-score values.
