# RosterIQ

Open [Player discovery](http://localhost:3000/) for the configured current
regular season. Choose NFL or NBA, then **Per game** or **Season totals**.
Search by name or type a team abbreviation to narrow the rankings. Change
**Player pool** to **Current pool** to include players without a complete
score. [Catalog](http://localhost:3000/#main) keeps individual source records
available for checking imports.

NFL uses source PPR per recorded game. Team D/ST ranks by sacks until league
scoring is available. NBA uses [NBA fantasy scoring](https://www.nba.com/news/nba-unveils-new-official-fantasy-scoring)
per played game. These baselines may differ from your league settings.
Open a player for game history and the evidence behind the numbers.

Migration `0010` adds season-specific NBA positions. New NBA refreshes request
eligibility automatically. After upgrading an existing database, populate
positions for already imported seasons without replacing the game logs.

```sh
docker compose exec api python -m app.nba.position_import
```

Catalog and Player Discovery include roster-status filters and provider evidence.
Refresh the existing NFL catalog's roster metadata using the current season:

```sh
docker compose exec api python -m app.providers.import_players --season 2026 --existing-only --cache /home/appuser/.cache/rosteriq/roster-sleeper.json
```

This tracked import enriches existing player IDs with Sleeper team, status, active
flag and verified fetch time, plus current-season nflverse roster codes and week.
It does not reseed the catalog. A cached replay retains the original verified fetch
time when available. Both sources lack a verified per-player publication timestamp,
so freshness describes fetch age (24 hours), and nflverse week indicates the
recorded roster period.

Sleeper's undocumented Active/Inactive combinations are kept as raw evidence.
Explicit nflverse RET and UFA codes report retirement and unrestricted free agency.
CUT and other codes remain raw evidence. The latest current-season roster row is
matched by exact Sleeper ID, with contradictory GSIS IDs and tied discordant rows
flagged as conflicting. A conflicting team assignment also requires review.
Missing team, missing source record, and stale evidence have distinct labels.
Free agency here describes professional roster evidence, independent of league
availability.

The NBA box-score imports supply last-observed teams and game dates. Current NBA
career/roster status remains unknown. SportsDataverse documents ESPN roster and
player core feeds, but the current installed adapter validates historical box
scores and schedules only. Current roster coverage requires a separate validated
adapter.

Sources: [Sleeper API](https://docs.sleeper.com/),
[nflverse roster data](https://nflreadr.nflverse.com/reference/load_rosters.html),
[roster status dictionary](https://nflverse.github.io/dictionary/#rosters.status),
[hoopR NBA sources](https://github.com/sportsdataverse/hoopR-nba-data).

Open [NFL research](http://localhost:3000/#nfl), choose **D/ST** in Position, select a
season and click **Force refresh NFL data**. Select a franchise for weekly logs. In
Discovery, choose **D/ST** in the NFL Position filter. Migration 0007 adds unit
and game tables. Each season from 2023 through the configured NFL season has
its own snapshot and refresh time under `/api/v1/nfl/defenses`. Use GET on
that path, `/status` or `/{team}/games`, and POST to `/refresh?season=2026`
with the `X-RosterIQ-Refresh: 1` header. Athlete refreshes run separately.

[Sleeper](https://docs.sleeper.com/) DEF codes identify 32 whole units.
[nflverse weekly team stats](https://nflreadr.nflverse.com/reference/load_team_stats.html)
supply the counts. The Rams use LA in nflverse and LAR in Sleeper.
The importer checks both sides against the schedule, rejects incomplete
replacements and commits corrected stats and identities together. Missing
weeks contribute no observations. A gap alone cannot establish a bye.
Opponent fumble recoveries include all units. Scoreboard points include all
opposing scores. Fantasy points and fantasy-specific points and yards allowed
remain unavailable because scoring attribution varies by league.

Open `http://localhost:3000/#discover` for canonical player discovery: alternate
source names, sport/team/position filters, identity status and linked game logs.
See [discovery rules and NBA catalog backfill](docs/architecture/player-discovery.md).

Player game history now supports opponent, date, game-status and participation
filters with pagination. NBA refreshes include the free schedule feed; both sports
show source freshness and upcoming context for the player's last observed team.
See [game-log API and design notes](docs/architecture/game-log-research.md) for
request parameters, summary semantics and explicit source coverage limitations.

Explainable NBA/NFL trend evidence is available at `/api/v1/trends?sport=NBA`
and `/api/v1/trends?sport=NFL`. It separates opportunity and production changes,
uses non-overlapping windows, and reports insufficient samples explicitly.
Open `http://localhost:3000/#trends` for rising/falling views, sport/position/window
filters, source freshness, and the exact games behind each comparison. NBA and NFL
research pages link directly to their sport's trend view. See
[trend rules and examples](docs/architecture/trends.md), or try the API through
`http://localhost:8000/docs`.

The [trend evaluation protocol](docs/architecture/trend-evaluation.md) shows how
to capture current public observations and compare trend labels against a later
holdout.

In **Discover**, check two to four players or team defenses and use **Compare**.
Selections survive searches, pagination and browser Back within the app. Switching
sports or changing between players and D/ST clears them. You can also open
`http://localhost:3000/#compare` for standalone historical comparisons.
Choose two to four canonical athletes, source identities awaiting resolution,
or NFL D/ST units of the same asset type. Season, phase and optional date bounds
apply to all selections. The URL stores the stable identity keys and period.
The comparison API reuses existing historical summaries with actual game counts,
weighted percentage components, missing-value coverage and source refresh times.
NBA denominators include explicitly played games. NFL and D/ST denominators use
recorded games. A source identity with no matching statistical record remains
visible with unavailable metrics. Conflicting statistical mappings require review.

**Per game** and **Totals** switch the comparison highlights and the first
number in each counting row. Shared links preserve that choice. The NBA summary
uses the standard nine categories. NFL highlights distinguish interceptions
thrown from team takeaways. Lower turnovers, interceptions thrown, fumbles lost
and scoreboard points allowed lead. A stat must be available for every selection.
Shared leads are marked when another selection trails at the displayed precision.
Minutes, attempts and advanced metrics remain context.

For a regular-season roster preview, include a player on your team and a possible
pickup. In Compare, choose **Use my league**, select a matching team and **Check
provider availability**. A fresh, complete league snapshot and a confirmed free
agent or waiver candidate on the checked provider page unlock a read-only preview
using your league settings. Only resolved identities qualify. Sleeper supports
ownership only. Shared links omit league, roster and preview details.

**Historical team fit** in Compare and My Teams uses league points per game
or counts each saved category priority once. With no priorities, it uses all
configured categories. Counts are normalized per game even when the public
table shows totals. Shooting impact uses the whole roster's combined makes and
attempts. Ties, blocked moves and incomplete evidence produce no winner.
This comparison describes past games and does not predict a matchup or submit a move.

NFL Trends supports **D/ST** in the existing Position filter. Compare average
sacks and interceptions over disjoint recorded team-game windows. Rising means
an increase in the selected event count per game. The classification threshold
is the larger of 10% of the baseline or one sack / half an interception per
game, respectively. Missing metric values or incomplete samples remain
insufficient evidence. Select a defense to inspect both game windows. The
defense import has independent freshness metadata and raw team observations.
Fantasy D/ST scoring is unavailable. Refresh team data from NFL Research with
D/ST selected.

NBA research is available at `http://localhost:3000/#nba`: free SportsDataverse/
hoopR ESPN box scores, season totals and per-played-game averages, last 3/5 games,
date filters, game logs, and force refresh with last-success timestamps. The initial
history window is 2023–24 through 2026–27 (`NBA_SEASON=2026`, starting year).
See [NBA source and design notes](docs/architecture/nba-research.md) for attribution,
participation rules, validation evidence and limitations.

## NFL research and game logs

Open **NFL research** in the navigation bar (or `http://localhost:3000/#nfl`). Select a
season, regular season/postseason, position, or player name. Click a column to sort
season totals and a player to open weekly game logs. Verified catalog profiles also
show their current-season logs. The interface uses a responsive navy/teal theme.

**Force refresh NFL data** downloads the selected season's latest nflverse weekly
player stats, team opportunity counts, and nfldata schedule. It shows progress, the last successful refresh, source
fetch time, and latest game date in the feed. Failures preserve previous data and
the last successful timestamp. Overlapping refreshes return 409; repeat attempts
within one minute return 429. Nothing runs on a timer or in a queue.

Supported seasons start at 2023 and end at `NFL_SEASON` (default 2026); set that
environment variable at the new season boundary. Historical seasons load on demand
using the same button. Refreshing a season is atomic and handles source corrections.
Anonymous source rows are excluded and counted in import history. Missing stats
remain missing; absent logs do not prove a bye, DNP, or zero production.

Migration 0009 adds team counts for passing attempts, carries and targets.
Research exposes sortable shares over the exact matching team games in each selected
window. Open a player to inspect the team denominators in each log. An older
import needs a season refresh before shares become available.

The NBA and NFL research pages include an **Advanced** Statistics view for
historical efficiency, workload and consistency. Open game logs for metric
definitions, coverage, home/away and opponent splits, and upcoming recorded
fixtures. The [advanced metrics design](docs/architecture/advanced-metrics.md)
describes the formulas and supported data.

New API endpoints: `GET /api/v1/nfl/status`, `GET /api/v1/nfl/players`,
`GET /api/v1/nfl/players/{gsis_id}/games`, `GET /api/v1/nfl/catalog/{player_id}`,
and `POST /api/v1/nfl/refresh?season=2026` with header `X-RosterIQ-Refresh: 1`.
The first three accept `season`; players/games accept `season_type=REG|POST`.
Player totals support `q`, `position`, `sort`, `direction`, `limit`, and `offset`.

Rebuild both images and run `docker compose up -d` to apply pending migrations
and start the app. The application remains bound to localhost and has no user
authentication; add authorization before exposing refresh operations publicly.
On a custom-CA network, mount the CA read-only into the API container and set
`SSL_CERT_FILE` to its container path. Do not disable TLS verification. The existing
build secret configures image builds only, not runtime provider downloads.

Data: [nflverse](https://github.com/nflverse/nflverse-data) under CC BY 4.0 and
[nfldata / Lee Sharpe](https://github.com/nflverse/nfldata). RosterIQ normalizes
weekly records and aggregates totals. PPR is source-provided scoring, not a personal
league formula. Team denominators, D/ST scores, participation reasons, and in-season
routes remain outside this baseline. See [design notes](docs/architecture/nfl-research.md).

An NFL/NBA fantasy analytics learning project: a React/TypeScript player catalog,
FastAPI modular monolith, and PostgreSQL. Frontend and backend live in one repository
but remain separate applications, dependencies, images, and check suites.

**MVP 1** is the player catalog, Sleeper player import, and React UI baseline.
See [MVP 1 scope](docs/releases/MVP-1.md) and [how to review and work on issues](CONTRIBUTING.md).

## Product direction and tasks

The next phase adds multi-platform team imports and explainable NBA/NFL research.
See the [prioritized implementation backlog](docs/BACKLOG.md) for task status,
acceptance criteria, and dependencies, and the [research/design notes](docs/research/fantasy-analytics.md)
for metric priorities, source constraints, scoring considerations, and open questions.
Confirmed platforms are Yahoo NBA, ESPN NFL, and Sleeper NFL. Planned features in
these documents are not yet implemented.

## Run the full stack

Install Docker Desktop (Linux containers) or Docker Engine with Compose 2.24.4+.
From the repository root, on Windows, macOS, or Linux:

```sh
docker compose up --build -d --wait
```

- UI: http://localhost:3000
- API docs through the UI proxy: http://localhost:3000/docs
- Direct API docs: http://localhost:8000/docs
- Database: localhost:5432, database/user/password `rosteriq` (local development only)

Compose waits for PostgreSQL, runs Alembic migrations, starts the API, then serves
React's production build from unprivileged nginx. Ports bind only to localhost.
The browser uses relative `/api` and `/health` URLs; nginx proxies to the API.
CORS settings and browser-facing backend environment variables are unnecessary.

```sh
docker compose ps -a
docker compose logs api frontend migrate
docker compose down
```

The existing `postgres_data` volume is retained after the folder move. Keep running
Compose from this root under the same project name. `down --volumes` deletes the
app's data; ordinary `down` retains it. An empty database shows an import prompt.

## Develop with live reload

```sh
docker compose -f compose.yaml -f compose.dev.yaml up --build -d --wait
```

Open http://localhost:5173. Edit `frontend/src/` or `backend/app/`; Vite and Uvicorn
reload automatically. Node dependencies live in the Linux image, avoiding platform
conflicts with Windows node_modules. Rebuild when package manifests or container
configuration changes. Vite proxies API requests to `api:8000` inside Compose.

To return to the production-style UI at port 3000:

```sh
docker compose down
docker compose up --build -d --wait
```

Optional native development: use Python 3.12+ and Node 22.12+ (host Node 16 is too old).
From the root install Python dependencies with
`python -m pip install -e './backend[dev]'`, then run Alembic/Uvicorn from `backend/`.
Copy `backend/.env.example` to `backend/.env`; environment variables override it.
From `frontend/`, run `npm ci` and `npm run dev`. Vite defaults to proxying
`http://127.0.0.1:8000`; set `API_PROXY_TARGET` to change that server-side address.
After moving the backend, reinstall any old editable Python installation that
still points to the former root-level `app/` folder.

## Linux container checks

See [the testing workflow](docs/TESTING.md) for the fast edit loop, final checks,
measured timings, and rules for avoiding unnecessary reruns.

These same commands run in CI; no host Python or Node installation is required:

```sh
docker compose -p rosteriq-checks -f compose.test.yaml run --build --rm checks
docker compose -p rosteriq-checks -f compose.test.yaml run --build --rm frontend-checks
docker compose -p rosteriq-checks -f compose.test.yaml down --volumes
```

Backend checks: Ruff lint/format, SQLite tests, migration upgrade, schema drift,
PostgreSQL tests, migration downgrade/upgrade, and another drift check. The temporary
test database exposes no host ports and is separate from the app database.

Frontend checks: ESLint, Vitest/React Testing Library, TypeScript, and production build.
Component tests cover live counts, search, sport filtering, pagination reset, details,
and connection errors/retry using mocked API responses. No external provider requests
are made during tests. The committed npm lockfile is consumed with `npm ci`.

Full-stack Chromium smoke test (runs in its own isolated Compose project):

```sh
docker compose -p rosteriq-e2e -f compose.yaml -f compose.e2e.yaml run --build --rm browser
docker compose -p rosteriq-e2e -f compose.yaml -f compose.e2e.yaml down --volumes
```

This checks the served UI, API proxy, readiness, desktop layout, and mobile overflow.
When the database contains players, it also checks search and details. The clean CI
stack starts empty; component tests independently cover populated states. Test screenshots
and traces are written inside the browser container's `test-results/`. To retain them,
mount an output directory or copy from a named test container before removing it.
Always run cleanup after checks, including failures. Never reuse the main app's
project name for the e2e commands, because their cleanup removes that project's data.

## Custom certificate authorities

If package downloads fail with `CERTIFICATE_VERIFY_FAILED` on your network, supply
an approved PEM CA bundle as a build secret. On this Windows machine the public
certificates were exported from trusted Windows stores to `.local/build-ca.pem`.
This local file is not committed or copied into images. TLS verification stays enabled.

```sh
docker build --secret id=custom_ca,src=.local/build-ca.pem -t rosteriq-api -t rosteriq-migrate ./backend
docker build --secret id=custom_ca,src=.local/build-ca.pem -t rosteriq-frontend ./frontend
docker compose up -d --no-build --wait

docker build --target checks --secret id=custom_ca,src=.local/build-ca.pem -t rosteriq-checks ./backend
docker build --target checks --secret id=custom_ca,src=.local/build-ca.pem -t rosteriq-frontend-checks ./frontend
docker compose -p rosteriq-checks -f compose.test.yaml run --rm checks
docker compose -p rosteriq-checks -f compose.test.yaml run --rm frontend-checks
docker compose -p rosteriq-checks -f compose.test.yaml down --volumes
```

For live reload build the frontend with `--target development -t rosteriq-frontend-dev`
using the same secret, then run the development Compose command without `--build`.
For browser checks build `--target browser -t rosteriq-browser` from `./frontend`
with the secret, then run the browser Compose command without `--build`.
Rebuild after changing source; these images contain a snapshot of the files.

## Player API and UI

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/api/v1/players` | Create; 201 and Location, or 409 for duplicate provider identity |
| GET | `/api/v1/players?q=mahomes&sport=NFL&limit=20&offset=0` | Search, filter, paginate |
| GET | `/api/v1/players/{uuid}` | Player details or 404 |
| GET | `/health/live` | Process liveness |
| GET | `/health/ready` | Database connectivity; 503 when unavailable |

Create example (PowerShell):

```powershell
$body = @{ provider = 'example'; provider_player_id = '123'; name = 'Example Player'; sport = 'NFL'; team = 'KC'; position = 'QB' } | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/api/v1/players -Method Post -ContentType 'application/json' -Body $body
```

The UI displays real catalog counts, literal name search, sport selection, pagination,
player details, and backend readiness checked every 30 seconds. Refresh rereads the
local database; it does not trigger a provider import. NBA's count can legitimately
be zero because the first provider import covers NFL. No projections or simulated
fantasy statistics are displayed. Provider import history is available through the
read API; it is not displayed in this catalog UI yet.

`sport` accepts `NFL` or `NBA`; limits are 1–100, offsets nonnegative. Invalid inputs
return 422. Team and position are optional free text. Input is trimmed; blank values
and unknown body fields are rejected. Provider names are lowercased; provider IDs
are case-sensitive strings. Search is a case-insensitive literal substring of 1–150
characters: SQL wildcards `%` and `_` are escaped and values are parameterized.
Counts apply to the combined filters. Simple scans are sufficient for this catalog;
trigram indexing can follow measured performance needs.

The internal UUID and unique `(provider, sport, provider_player_id)` tuple serve different
purposes. Different providers retain separate catalog records for the same real
player; identity mappings can link them to one canonical fantasy asset. Pages sort
by immutable UUID on a fixed dataset; concurrent inserts can shift offset pages.
Count/page queries use PostgreSQL's default isolation, so concurrent writes can
briefly make their snapshots differ. Cursor pagination remains future work.

## Canonical identities (RIQ-01)

The `identities` module adds canonical athletes and NFL team defenses, sport-scoped
provider mappings, trusted-ID resolution, and explicit manual review. Existing
player UUIDs, URLs, and JSON fields remain unchanged. The same provider ID can now
exist once per sport. Names never trigger automatic cross-provider links.

- `GET /api/v1/identities?unresolved_only=true&limit=20&offset=0` lists unresolved
  identities, their source IDs, reasons, and trusted references for review.
- `GET /api/v1/identities?player_id={uuid}` finds a catalog record's mapping.
- Optional `sport=NFL` or `sport=NBA` filters either view.

After building the updated API image and applying migrations, CLI operations run
in Linux on any supported host:

```sh
docker compose run --rm api python -m app.identities.cli review
docker compose run --rm api python -m app.identities.cli backfill
docker compose run --rm api python -m app.identities.cli link --identity-id ID --asset-id ID --reason "Verified source IDs"
# Only after review confirms there is no existing canonical asset:
docker compose run --rm api python -m app.identities.cli create --identity-id ID --reason "Reviewed; no existing match"
```

Replace `ID` with the respective UUID. Backfill is repeatable; upgrade `0002`
already backfills existing catalog rows. Manual linking requires a compatible
asset and an evidence note; it cannot reassign an existing link. No public write
endpoint accepts claims that a source ID is trusted.

See [identity design and migration notes](docs/architecture/identities.md) for the
data model, Python/SQLAlchemy decisions, and rollback limitations. League adapters
will supply vetted cross-provider IDs in later tasks; this change does not fetch
Yahoo/ESPN rosters. The existing player-only Sleeper import still skips defenses;
future roster adapters can preserve them as `TEAM_DEFENSE` assets.

## Sleeper NFL import

The CLI now records each attempt and returns its `run_id`. Inspect
`/api/v1/imports/runs` and `/api/v1/imports/freshness` for outcome, row counts,
cache reuse, and data age. Apply migration `0003` before using the updated CLI.
See [import history design](docs/architecture/import-history.md) for transaction
boundaries, timestamp meanings, and interruption detection.

The next statistical adapters use the [source decision record](docs/research/statistical-sources.md).
NFL baseline samples are verified; NBA game-stat access still requires a provider
access decision. No paid subscriptions have been introduced.

The first adapter uses [Sleeper's documented player catalog](https://docs.sleeper.com/).
No API key is required for this non-commercial learning project. From the repository
root, keep the cached snapshot on the host between one-off container runs:

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
# Download the current nflverse player metadata once (refresh before each season):
Invoke-WebRequest https://github.com/nflverse/nflverse-data/releases/download/players/players.csv -OutFile .local/nflverse-players.csv
docker compose run --rm -v "${PWD}/.local:/data" api python -m app.providers.import_players --cache /data/sleeper-nfl.json --season 2026 --activity-file /data/nflverse-players.csv
# Repeat offline without downloading:
docker compose run --rm -v "${PWD}/.local:/data" api python -m app.providers.import_players --file /data/sleeper-nfl.json --season 2026 --activity-file /data/nflverse-players.csv
```

The season is explicit: the 2026 NFL seed excludes confirmed last-active seasons
before 2023. This is anchored to the season, not today's date. Recent players and
rookies remain eligible. Activity evidence joins on GSIS IDs or unique ESPN IDs,
never names or ages. Conflicting identifiers are retained for review;
unknown activity is retained for review. The nflverse `last_season` field indicates
last active season, not a guaranteed game appearance, so this removes confirmed
older records without pretending to implement a complete game-log filter.
The CSV must include the selected season; stale or duplicate-ID inputs fail closed.
See the [nflverse field definitions](https://nflreadr.nflverse.com/articles/dictionary_players.html).

To clean an existing seed, back up PostgreSQL first, then append `--prune-obsolete`
to the import command. Cleanup deletes matching old players, their seed mappings,
and their isolated canonical assets in the same transaction as the import.
It refuses manually resolved or shared identities; foreign keys guard linked data.
Normal imports exclude older players but do not delete existing rows. This policy
currently applies to the NFL Sleeper seed; NBA awaits its own activity source.

On macOS/Linux use `curl -L -o .local/nflverse-players.csv URL` for the CSV download,
`mkdir -p .local` and `-v "$(pwd)/.local:/data"`. Ensure the mounted
cache directory is writable by the container's appuser. On custom-CA networks,
export `SSL_CERT_FILE=/data/build-ca.pem` into the one-off container with
`-e SSL_CERT_FILE=/data/build-ca.pem` when fetching; offline imports need no CA file.
Existing root-level `.local/sleeper-nfl.json` snapshots survive the folder refactor.

Sleeper asks callers to fetch at most once per day. The cache is reused for 24 hours;
keep it between runs and run one importer at a time. It is a local cache, not a
shared rate limiter. `--file` never uses HTTP. Fetches have a 30-second socket timeout,
a 50 MiB response limit, and no automatic retries. Invalid downloads do not replace
an older cache. Failed commands exit with code 1.

Provider data is validated before writes; defenses are skipped and other malformed
records reject the snapshot. The namespace is `sleeper:nfl`. PostgreSQL upsert updates
name, team, and position while preserving UUID/creation time. One transaction covers
all batches; database failures roll back. Players missing from a newer snapshot are
retained. `processed` counts inserted plus updated records; defenses are counted
separately. Reimporting does not duplicate identities. There is no public import endpoint.

## My Teams and roster imports (MVP 3)

Open [My Teams](http://localhost:3000/#teams), choose **Import roster**, and
preview one of the Yahoo NBA, ESPN NFL or Sleeper NFL demo files.
Choose **Apply roster** to save it and view the roster. Alternatively, upload
your own version 1 JSON document. Demo imports create clearly labeled saved
profiles; previewing is read-only.

The roster importer validates the file, retains historical roster snapshots
and reports unresolved player IDs, source freshness and settings gaps.
See [manual roster imports](docs/architecture/roster-import.md) for the
file format, CLI commands and API.

### Connect Sleeper NFL

In **My Teams**, choose **Connect Sleeper**, enter your username, user ID or
league ID and the NFL season, and discover leagues. Select the league and
managed roster, preview coverage and choose **Connect & sync**. **Sync Sleeper**
fetches the latest snapshot on demand. The integration uses Sleeper's read-only
public API and requires no credentials. [Sleeper API](https://docs.sleeper.com/)

See [Sleeper synchronization](docs/architecture/sleeper-sync.md) for the API,
source evidence, failure handling and implementation details.

### Connect Yahoo NBA

Yahoo requires reviewed read-only Fantasy Sports API access. Apply via the
[Yahoo Sports developer portal](https://sports.yahoo.com/developer/access/),
then configure the approved OAuth app and encryption key locally using
[Yahoo setup and synchronization](docs/architecture/yahoo-sync.md).
Open **My Teams → Connect Yahoo** to authorize the account, find its teams,
preview roster coverage, and synchronize. The saved league also supports a
live, paginated free-agent and waiver view. Yahoo credentials stay in the
backend. Live access requires the owner's approved application and consent.

### Connect ESPN NFL

Open **My Teams → Connect ESPN**. Use a publicly viewable league ID and select
your team, or configure your own ESPN session cookies in the local backend
environment to discover your signed-in account's NFL teams. Preview, connect
and refresh each saved team, and view league free agents or waivers. ESPN uses
an unofficial read-only route, with the manual roster import as fallback.
See [ESPN setup and synchronization](docs/architecture/espn-sync.md), including
the public identity enrichment command and private-session configuration.

## Historical league scoring (MVP 3)

Open **My Teams**, select an imported team, and choose a matched player or
D/ST in **Historical league scoring**. Use the optional date range and
calculate to see fantasy points or NBA category contributions under the saved
league rules. The result shows the scoring settings version, observed games,
and any gaps that prevent a complete score.

See [historical league scoring](docs/architecture/league-scoring.md) for rule
support, examples, and the API.

## Review imported league settings (MVP 3)

Open **League settings** for a team in **My Teams**. The review shows the
settings version saved with that roster and labels its provider sync or manual
import. It displays scoring weights and bonuses, positions and roster slots,
lineup locks, waiver settings, and weekly and season acquisition limits.
**Needs verification** identifies settings the import left unresolved.

For NBA category leagues, **Pickup priorities** in **NBA category strategy**
saves personal choices for that team in the current browser. League scoring uses the
saved league settings. Yahoo setup and the manual roster format are documented
in [Yahoo synchronization](docs/architecture/yahoo-sync.md) and
[roster imports](docs/architecture/roster-import.md).

## League context in research (MVP 3)

Choose **Use my league** in Discovery, NFL, NBA, or Trends, then select a saved
team. Research rows show league ownership and provider eligibility where
verified. The availability filter applies to the current results page.

Use **Check provider availability** for ESPN or Yahoo after syncing a fresh
league-wide roster. The control pages through provider-confirmed free agents
and waivers. An unmatched row remains unknown. Sleeper currently shows roster
ownership. Research keeps its displayed scoring basis and shows the saved
league rules version and any configuration gaps alongside it.

The read-only API is
`GET /api/v1/profiles/managed-teams/{id}/research-context`.
It returns evidence keyed by canonical asset and verified game-log identity.
Passing `availability_offset` requests provider pages in increments of 25.
Passing `snapshot_id` ensures evidence is tied to the displayed snapshot.

## NBA waiver wire

In **My Teams**, select an NBA category team with a fresh league-wide roster
and choose **Rank pickups**. RosterIQ checks a provider page of free agents and
waiver candidates against your starters and bench. Each pickup gets at most
one suggested drop. Expand **Review** for tradeoffs, slot changes and waiver
checks, then preview the pair to recheck availability. No move is submitted.
Choose **Model swap in matchup planner** to carry both players and their
historical per-game rates into the current matchup and any saved upcoming
matchups. Set each matchup's scoreboard and remaining production, then
confirm usable starts to compare keeping your roster with making the swap.
Model a second waiver swap to compare the two most recently selected pairs.
Both use the same keep-roster estimates. Confirm usable starts separately for
each pair and week, then read the category edge across saved matchups.
With matchup estimates in place, select tied or trailing categories under
**Find pickups for this matchup** and rank waiver candidates for that week.
This focus applies to the current waiver search. Your team strategy stays saved.
Model a pickup from that search to see its **Waiver target outcomes**. The
planner carries the selected categories into the saved swap and shows how each
one changes in the selected week once usable starts are confirmed.
When comparing two pickups, choose **Waiver targets** to score both swaps
across saved weeks using the categories targeted by either swap.
**Test one fewer start** adds a second edge column that removes one confirmed
start from the selected pickup in each saved week. The confirmed estimates
remain in the comparison for reference.
Select a week’s starts in the comparison table to jump straight to that
pickup’s inputs. If the week needs dates, the planner opens the missing date first.
After confirming starts for a matchup, open **What if the pickup starts fewer
games?** to see which category outcomes change. The scenario keeps the drop's
lost starts fixed and preserves the confirmed plan.
The selected swaps reopen with your matchup plan in the same browser while
the roster snapshot matches. Syncing a changed roster requires selecting
current waiver swaps again. **Clear saved waiver swaps** removes the two
selections and keeps the saved matchups. Recheck availability before making a move.

- Each saved priority gained scores +1 and each lost scores −1. The board
  shows positive scores with verified lineup fit and no known acquisition block.
  Unknown evidence in a focus category rules out a swap.
- Without saved priorities, the board targets categories where the roster
  trails the median of at least three other teams. If there are no confirmed
  gaps, it uses all configured categories. Team needs also break ties, followed
  by overall category balance, evidence coverage and fewer lineup changes.
  In **NBA category strategy**, select categories or apply a suggested group,
  then choose **Rank waiver pickups** to open the board with that focus. Use
  **Use all categories** for a balanced ranking, or **Clear priorities** to let
  the waiver board choose the focus. Paging keeps the focus used when you ranked.
- The 30-day window ends on the latest rostered regular-season game on or before
  the snapshot date. Each player needs three played games. League comparisons
  require observations for at least 75% of each team's starters and bench and
  use per-game production. Swap percentages use combined roster makes and
  attempts. Missing roster evidence can prevent a shooting recommendation.

The read-only `GET /api/v1/profiles/managed-teams/{id}/waiver-board` takes
`snapshot_id`, optional repeated `priority` keys and an `availability_offset`
in steps of 25. Rankings are local to the checked page. This feature requires
NBA category scoring and provider availability. Points leagues and NFL teams
retain their existing comparison tools.

## Add/drop comparison (MVP 4)

In **My Teams**, open **Add/drop comparison** and check available players.
For an NBA categories league, select the player to drop and click **Rank NBA
replacements**. The list uses the priorities from **NBA category strategy** and
shows each candidate's category impact and required slot changes.
Choose a free agent or waiver candidate, choose a current starter or bench player,
and compare historical contributions under the saved league rules. The result
shows availability and roster checks, sample dates, and any imported upcoming
schedule dates for each player's last observed professional team.

**Save manual plan** rechecks the move and keeps a browser-local copy. Use the
provider link to review and complete it in the fantasy app.

Open a saved manual plan to record an outcome after reviewing the move in
the fantasy app. The plan shows your recorded status and when you saved it.

In **My Teams**, choose a Sleeper or signed-in ESPN team, select an NFL week,
and click **Load transactions**. The history shows provider-reported moves
and waiver outcomes when available. ESPN also shows recorded lineup slot changes.
An ESPN team saved through public access needs to be connected through its
managing account to load history.

For a connected Yahoo NBA team, **Load transactions** shows recent completed
adds, drops, and trades for the saved season. Yahoo limits what its recent
feed returns. Check Yahoo for pending claims, lineup changes, or earlier moves.

The [comparison notes](docs/architecture/add-drop-comparison.md) describe
coverage, NBA percentage calculations, and the provider handoff.

The [NBA category strategy panel](docs/architecture/nba-category-strategy.md)
shows position depth and suggests priorities from recent league roster
evidence. Pick the categories you want to use in add/drop research.

The [NBA matchup planner](docs/architecture/nba-matchup-planner.md) compares
keeping your roster with a pickup against current and upcoming opponents
using manual scoreboards and remaining-start estimates.

## Fantasy league profiles (MVP 3)

The `/api/v1/profiles` endpoints create accounts, league seasons and managed
fantasy teams. The league holds immutable settings versions and reports
missing configuration fields. Accounts can share a fantasy team across the
same league season. Browse the fantasy profiles tag in the [local API docs](http://localhost:8000/docs).

See [league profiles](docs/architecture/league-profiles.md) for API examples,
identity constraints, settings versioning and the next roster import steps.
Migration 0011 is additive. Synthetic profile tests cover Yahoo NBA, ESPN NFL,
Sleeper NFL and multiple accounts.

The [NBA trade suggestions panel](docs/architecture/nba-trade-suggestions.md)
compares one-for-one proposals with the other teams in a saved NBA league.

## Fantasy actions (MVP 4)

The [provider capability review](docs/architecture/fantasy-action-capabilities.md)
covers lineup changes, waivers, adds and drops, and trades. The manual handoff
workflow lets you preview supported decisions in RosterIQ and complete them
in Yahoo Fantasy, ESPN Fantasy, or Sleeper. The review describes how to qualify a
future write integration.

## MVP 2.5 readiness

Public research import history is restricted to the registered public datasets.
Discovery batches source freshness lookups. Catalog game history uses
`GET /api/v1/players/{player_id}/research` for either sport, with explicit
available, missing and ambiguous link states. Public research filters persist
when navigating away and returning within the app.

To improve existing NFL identity coverage, preview the exact-ID
[DynastyProcess crosswalk](https://nflreadr.nflverse.com/reference/load_ff_playerids.html):

```sh
docker compose exec api python -m app.nfl.identity_import
docker compose exec api python -m app.nfl.identity_import --apply
```

The importer retains established canonical links and skips ambiguous or conflicting
source evidence. It records the crosswalk snapshot hash on verified links.
The official Sleeper and nflverse adapters continue to work independently.

CI exercises both an empty database and deterministic synthetic data. The
seed service belongs to the disposable browser Compose project.

```sh
docker compose -p rosteriq-e2e -f compose.yaml -f compose.e2e.yaml run --build --rm browser
docker compose -p rosteriq-e2e -f compose.yaml -f compose.e2e.yaml run --rm seed-browser
docker compose -p rosteriq-e2e -f compose.yaml -f compose.e2e.yaml run --rm -e REQUIRE_POPULATED=1 browser
docker compose -p rosteriq-e2e -f compose.yaml -f compose.e2e.yaml down --volumes
```

See [architecture readiness](docs/architecture/mvp-3-readiness.md) for the
profile integration prerequisites and implementation notes.

## Structure and design

```text
backend/
  app/
    core/                shared settings, research calculations, DTOs and dependencies
    db.py                ORM base, engine, request-scoped sessions
    main.py              application factory and lifecycle
    health.py            operational probes
    players/             models, DTOs, HTTP routes, use cases
    identities/          canonical assets, provider mappings, resolution and review CLI
    providers/           Sleeper adapter and explicit import CLI
    imports/             public import history and freshness
    nfl/                 weekly stats, schedules, team D/ST and identity enrichment
    nba/                 game logs, schedules and position eligibility
    trends/              explainable trend calculations
    profiles/            platform accounts, league seasons, teams and settings versions
      historical/        historical scoring and rule attribution
      research/          league ownership and provider availability evidence
  migrations/            Alembic schema versions
  tests/                 HTTP and provider tests
  scripts/check.py       portable check runner
  pyproject.toml
  Dockerfile
frontend/
  src/
    App.tsx              navigation, backend status and discovery filter state
    features/
      catalog/           catalog and player details
      discovery/        player search and ranking
      research/         NFL, NBA, trends, comparison and league context
      teams/            team selection, roster imports and scoring
    shared/              shared sports controls, game history and API helpers
    styles/              responsive layout and theme
  e2e/                   Chromium smoke test
  package-lock.json
  Dockerfile             development, checks, browser, and runtime targets
compose*.yaml             full stack, reload, isolated checks, browser checks
.github/workflows/        CI for backend, frontend, and full-stack browser checks
```

For a Java/AWS developer:

- **Modular monolith:** one backend process/database grouped by capability. React is
  a separate client in the same repository, so API/UI changes can share a commit.
- **FastAPI/Pydantic:** routers resemble Spring MVC controllers; schemas are runtime-
  validated DTOs. Type hints feed validation and OpenAPI. SQLAlchemy models resemble
  JPA entities. A pooled engine is shared; a Session is a request-scoped unit of work.
  A yield dependency closes it like try-with-resources. The service owns commits and
  rollback; expected unique errors become HTTP 409. Synchronous handlers keep learning
  the ORM straightforward. Alembic is analogous to Flyway/Liquibase; serving the API
  never creates tables implicitly.
- **React/TypeScript/Vite:** components compose the view; state drives render output.
  Small effects load data and cancel stale requests. Search is debounced by 300ms,
  filter changes reset pagination, and the native dialog provides keyboard focus
  containment. Typed API contracts live in one module; no global state library or
  client router is needed for one screen. See [React's Vite guidance](https://react.dev/learn/build-a-react-app-from-scratch)
  and [Vite's development proxy](https://vite.dev/config/server-options).
- **One origin:** production nginx serves static React assets and proxies API/docs
  requests; Vite performs the same role during development. Database credentials stay
  in the backend environment. Both runtime images run as non-root users.
- **Portability:** Linux images define Python/Node environments; host tools are optional.
  Source mounts enable fast iteration, while separate image targets keep test tools
  out of runtime images. Frontend installs are locked; backend dependency ranges are
  constrained but do not yet have a reproducible deployment lockfile.

Authentication, production secrets/TLS/deployment, Redis, queues, projections, and
NBA provider ingestion remain outside this starter's current scope.
