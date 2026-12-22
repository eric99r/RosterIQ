# Canonical player discovery (#19)

Open `/#discover` or request `GET /api/v1/discovery/players`. This is a read model
over existing provider identities, canonical athletes, catalog records and game
logs. The original `/players` API remains a provider-record API with stable UUIDs.
No schema migration, additional service or account connection is needed.

Filters include `sport`, `q`, `team`, `position`, `resolution=all|resolved|unresolved`,
`sort=name|last_observed|performance`, `direction=asc|desc`, `limit=1..100`, and `offset>=0`.
Default sorting is name ascending; stable identity IDs break name ties. Missing
observation dates sort last in either direction. Pagination occurs after grouping
and filtering, so a provider alias cannot produce an extra canonical result.

## Identity and search rules

Resolved mappings group by canonical asset UUID. Each unresolved provider identity
gets its own result with a null canonical ID and review reason. Matching names,
teams or positions never establish a link. D/ST assets are excluded from this
athlete search by default; `asset_type=TEAM_DEFENSE` selects franchise identities.
Sources and provenance remain inspectable in the details dialog.

Search names comprise the canonical name, mapped provider names and catalog names.
Unicode NFKD decomposition, case folding and removal of non-alphanumeric characters
make accents, punctuation and spacing optional. For example `jokic` matches
`Jokić`, and `n.jokic` matches `N. Jokic` when that name is recorded by a source.
This is substring search, not fuzzy matching: nicknames and transliterations are
not invented. Punctuation-only queries use literal matching rather than match-all.
Team filters match case-insensitive source abbreviations. NFL LA and LAR both
refer to the Rams. Team and opponent fields suggest abbreviations for the
selected sport. Research date shortcuts use inclusive calendar days through
the latest imported game for the season, so historical seasons are usable too.

## Position evidence

The NFL RB filter includes fullbacks. A fullback keeps the FB label in
results and uses the running back opportunity rules in trends.

NBA box scores often give only G or F. The optional
[ESPN fantasy player list](https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/2027/players?view=players_wl)
provides [roster slots](https://github.com/cwendt94/espn-api/blob/master/espn_api/basketball/constant.py).
The adapter requests the season ending year, joins the exact ESPN ID and stores
eligibility by season in `nba_positions`. Slots 0 through 4 give PG, SG, SF,
PF and C. The first position is the one-based default when it agrees with
the slots. Secondary slots are searchable too. Flex and bench slots are ignored.
This is an ESPN season snapshot and may differ from historical or Yahoo eligibility.

If ESPN cannot supply eligibility, the last saved slots remain available.
Otherwise the UI falls back to the raw box-score role. A broad G matches
the guard group but cannot establish PG or SG. The same rules apply to
discovery, research and trends. A season refresh preserves the original game
position for auditing. The backfill command in the README skips empty seasons.

## NBA catalog population

Successful NBA refreshes populate legacy catalog records by exact `espn:nba` ID.
Existing UUIDs and canonical links remain intact. New catalog UUIDs are deterministic;
unresolved source identities remain unresolved when attached to a catalog row.
This intentionally does not promote an unreviewed name match to a canonical athlete.

For previously imported data, run the idempotent, offline backfill:

```sh
docker compose exec api python -m app.players.catalog
```

Team/position come from the latest persisted game across all imported seasons,
using SQL row-number partitioning (equivalent to a Java repository query with a
window function). Reimporting an old season cannot overwrite newer attributes.
The existing NBA history restrictions remain in force; the backfill fetches nothing.

## Coverage and tradeoffs

The NBA and NFL tabs default to `current_only=true`. This includes athletes with
an observation in the configured current season or fresh explicit active-roster
evidence, excluding reported retired and free-agent athletes. D/ST includes all
verified franchise identities. The all-history pool retains older records for
research. Current-season observation is a proxy for participation, and NBA roster
status remains unverified without a current roster feed. Injuries, unsigned players,
and recent roster moves may require additional evidence.

NFL fantasy searches offer QB, RB (including FB), WR, TE and K.
Defense is represented exclusively by team D/ST identities. The same position
restriction applies to player discovery, comparison search, NFL research,
trends and catalog listings. The frontend catalog requests `fantasy_only=true`
to require a known fantasy position. Source records and their stable IDs remain
available for ingestion and historical identity maintenance.

`include_stats=true` attaches current regular-season aggregates for exact linked
source IDs. NBA averages use explicitly played games, NFL averages use recorded
logs, and D/ST uses verified team-level logs. The UI can switch between totals
and per-game averages; percentages use weighted makes and attempts. The
performance sort uses NBA fantasy points, NFL PPR points, or D/ST sacks according to the
chosen `stat_basis=averages|stats`, before pagination. Missing metrics remain null.
The discovery page requests `current_only=true&ranked_only=true&sort=performance&direction=desc`
for athletes. Rank is assigned within the selected position and roster pool
before name and team filters. Ties follow the stable name and identity order.
Ranking reads the score inputs for the pool, then computes full summaries and
advanced metrics for the visible page only. The broader pools keep unscored
entries after scored players.

[NBA fantasy points](https://www.nba.com/news/nba-unveils-new-official-fantasy-scoring)
use PTS + 1.2 × REB + 1.5 × AST + 3 × STL + 3 × BLK − TO. A missing component
in a played game makes the combined score unavailable. DNP and unknown
participation rows are excluded. NFL weekly rows with zero points count in
the average. Absent weeks provide no evidence of participation. The game-log
dialog shows position-specific rates and the recorded sample size.

Empty attributes are unknown; they are never filled from a
different player with a similar name. Last-observed team is not a current roster.
Catalog-only entries have unknown observation dates. Source refresh timestamps
describe imports, not the date of the athlete's latest appearance. A fresh import
does not imply that a retired athlete is currently active.

The endpoint groups the small imported directory in memory after SQL selects one
latest observation per statistical player. This keeps canonical grouping and
normalization consistent across SQLite and PostgreSQL without extra infrastructure.
At larger scale, measure latency before introducing a persisted search index.
Offset pagination is deterministic for unchanged data; imports between requests
can change result positions. No snapshot-pinned pagination is promised.

Tests cover trusted cross-provider aliases, unresolved same-name records, accent
normalization, literal wildcard input, stable pagination, filters, missing metadata,
repeat catalog backfill, and old-versus-new observation ordering. React/browser
checks cover paging, filters, provenance, retries and mobile layout.
