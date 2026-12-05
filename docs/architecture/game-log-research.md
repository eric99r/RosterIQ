# Player game-log research (#20)

NFL and NBA player game-log endpoints now accept `opponent`, `game_status`,
`participation`, `limit` (1–100, default 20), `offset`, and repeated `game_id`
parameters, alongside season, phase, date bounds and historical windows.
Existing consumers must paginate instead of assuming an entire season is returned.
The trend evidence client requests its exact game IDs with a sufficient page size.

Filtering happens before recent-window selection; pagination happens after summary
calculation. Consequently, changing pages never changes the displayed summary.
NBA recent windows count explicitly played observations; season history also shows
explicit DNP and unknown-participation records. Neither enters played averages.

The shared React explorer supplies filters, paging, full-selection summaries,
source freshness, snapshot identity, retry/empty states and upcoming team context.
The existing catalog-to-research links retain provider-scoped identities.

## Schedule and provenance

NBA imports also read the public SportsDataverse `espn_nba_schedules` release,
`nba_schedule_{ending_year}.csv`. The upstream season uses its ending year;
RosterIQ uses the starting year. The existing 2023 floor and season-relative
history limits still apply. No API key or paid subscription is required.

Migration 0006 adds `nba_games` without changing existing athletes or logs.
Until a season is refreshed, its existing logs have unknown game status.
Both feeds are validated before the transactional season replacement. A failure
preserves the previous logs and schedule. The import snapshot hash covers both
payloads; import row counts continue to describe player logs.

Game status and player participation are separate concepts: a final game does not
mean every rostered player participated. NBA final, scheduled, in-progress,
postponed and cancelled statuses come from explicit schedule values. Unrecognized
or unmatched statuses remain unknown. NFL scores indicate `result_available`,
not a verified final/live state. Zero scores are valid observations.

Upcoming fixtures use the player's last observed team in the selected season;
this is not a verified current roster. The view shows up to ten recorded fixtures
on or after today's UTC date. Missing fixtures never prove a bye. Missing player
rows never become zeroes or inferred DNPs. Bye classification remains unverified
until a complete authoritative schedule/participation source is available.

Refreshes replace the current corrected snapshot. Last-success timestamp and hash
identify that snapshot; this does not provide individual stat revision history.

## Design tradeoffs for Java developers

The frozen `LogFilters` dataclass is a small immutable request value object,
similar to a Java record. FastAPI validates and injects it through a dependency.
Services retain sport-specific aggregation while sharing filter and schedule
semantics. The React component shares presentation without forcing NFL and NBA
to pretend their source coverage is identical.

At this data volume, services filter one player's season in memory before
aggregation. SQL-only pagination would be cheaper per read but would need a
separate aggregate query with exactly matching window semantics. Revisit that
optimization when measurements justify it. No queues, Redis or projections are
introduced.

## Validation

Use the existing Linux Docker check pipeline in `docs/TESTING.md`. Focused
iteration: `python -m pytest tests/test_nba.py tests/test_nfl_history.py` inside
the checks image, then the full disposable PostgreSQL migration/test pipeline
once backend changes settle. Frontend checks cover filter resets, pagination,
retry and existing research/trend flows; browser checks exercise the running app.
Use `python -m pytest`, not the standalone entry point, with mounted sources so
imports resolve the current application rather than an older installed image.

Source: https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_nba_schedules
