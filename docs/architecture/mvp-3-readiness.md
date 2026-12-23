# RosterIQ architecture and flow review before MVP 3

Reviewed December 21, 2026 against merged `main` at `2948dfb` and local PostgreSQL revision `0009`.

**Decision.** Keep the modular monolith. Start [#2](https://github.com/eric99r/RosterIQ/issues/2) with synthetic profiles when the current issues are triaged. Before importing personal data, isolate profile information from general research. Before offering league availability, verify player matching and snapshot coverage. A roster can be useful while some of its players still lack statistics.

## MVP 2.5 implementation

Tracked in [#49](https://github.com/eric99r/RosterIQ/issues/49).
Public history reads enforce a source, dataset and scope allowlist, including
direct lookup by import ID. Discovery uses two window queries for freshness.
MVP 3 should use separate private profile sync history tied to managed teams
and platform accounts. The current app is a local single-user workspace.

Verified NFL GSIS/Sleeper pairs can be previewed and applied with the
DynastyProcess crosswalk command in the README. Existing canonical IDs are
preserved. Conflicting direct or ESPN evidence, non-unique pairs and an asset
already claimed by another GSIS ID are excluded. The resolution evidence includes
a hash of the crosswalk. Yahoo-specific matching belongs to its adapter in #8.

Shared request dependencies, aggregation and refresh errors live in `app.core`.
Research responses declare typed Pydantic models while retaining additive
evidence fields. Both catalog dialogs use a shared statistical identity resolver,
which also supplies comparison. Discovery retains filter state during navigation.
The browser CI job now seeds synthetic data after its empty-state run.
The populated comparison case requires NBA data explicitly.

Local verification against the imported 2023–26 database improved current-season
NFL identity coverage from 178/658 to 644/658. The importer linked 632 identities
across all imported years. Fourteen current-season statistical players remain
unresolved. The 32 D/ST franchise links are unchanged.

Ranked discovery now issues six database statements, including two freshness
queries, compared with 21 statements in the earlier one-match investigation.
Local ranked reads measured approximately 2.0 seconds for NFL, 0.8 seconds for
NBA and 0.05 seconds for D/ST after enrichment. Name searches retain sport and
position rank, which requires evaluating the whole eligible ranking pool.
These are local observations, not performance targets.

The review below records the pre-change findings and explains why the work
was prioritized. League-specific settings, private synchronization and complete
league availability will be implemented through MVP 3.

## What happens today (original review)

```mermaid
flowchart LR
    CLI[Sleeper catalog CLI] --> Catalog[Provider catalog]
    Catalog --> IDs[Provider identities]
    Refresh[Stats refresh] --> Sport[NBA, NFL and team D/ST adapters]
    Sport --> IDs
    IDs -->|verified links| Assets[Canonical assets]
    Sport --> Logs[Schedules and game logs]
    CLI --> Runs[Import history]
    Sport --> Runs
    Logs --> Reads[Discovery, research, comparison and trends]
    IDs --> Reads
    Assets --> Reads
    Runs --> Reads
    Catalog --> Reads
    Reads --> API[FastAPI]
    API --> UI[React via nginx or Vite]
```

- [Application startup](../../backend/app/main.py) wires the routers. [Database sessions](../../backend/app/db.py) share an engine. Alembic runs before the API starts. A service owns the transaction, much like a Spring application service. The [identity helpers](../../backend/app/identities/service.py) flush changes so constraints run while the caller can still roll everything back.
- [Import tracking](../../backend/app/imports/service.py) records attempts separately. Successful data writes and the success marker commit together. Failed attempts can be shown alongside the last good data. Reuse that behavior for rosters, with separate visibility and retention rules.
- [Catalog](../../backend/app/players/service.py) lists provider rows. [Discovery](../../backend/app/players/discovery.py) groups verified identities and keeps unresolved ones separate. [Comparison](../../backend/app/players/comparison.py) resolves selections to statistical IDs. Research and [trends](../../backend/app/trends/service.py) can work from source logs alone. A player appearing in research does **not** establish a match to an imported roster.
- [App.tsx](../../frontend/src/App.tsx) chooses a screen from the URL hash. Each screen fetches its own results. Only [comparison](../../frontend/src/Comparison.tsx) currently puts detailed selections into a shareable URL. The health indicator checks database connectivity. It says nothing about the age of statistics or a future league sync.

## Findings that affect correctness

### 1. Keep personal import information out of general research

**Before real data.** Discovery reads distinct import scopes and filters by source. In a disposable in-memory database, adding a synthetic Sleeper `league_rosters` run made its scope appear in NFL discovery. The [screen](../../frontend/src/Discovery.tsx) prints these scopes. The [run list, detail and freshness routes](../../backend/app/imports/router.py) also have no owner boundary. This was a simulated future import. No personal accounts were connected.

Allow only known public dataset and scope combinations in general reads, including the unfiltered discovery route. Keep private run metadata in a separate profile history or enforce visibility on every read, including lookup by run ID. Use internal IDs for references. Keep raw league exports, credentials and callback parameters out of public responses, logs, share links and test data. The current Compose stack binds to loopback and has no application sign-in. Treat it as a single-user workspace. Require authenticated ownership checks before shared access.

**Acceptance check.** A fake profile sync must be invisible to general discovery, import list, detail and freshness. Switching accounts must never show another account's team or sync failure.

### 2. Resolve roster entries independently of catalog rows

Local snapshot, season starting in 2026. These are measurements of the imported data, not estimates of coverage for any particular fantasy team.

| Scope | Observed | Consequence |
| --- | --- | --- |
| NFL regular season, distinct GSIS IDs at QB/RB/FB/WR/TE/K | 178 of 658 linked to Sleeper through a canonical asset | 480 lack trusted references. A Sleeper roster can contain players with game logs that the app cannot yet connect. |
| NBA across imported seasons | 888 ESPN identities with catalog rows, zero canonical links | Exact ESPN lookups work. Yahoo-to-ESPN matching needs evidence or review. |
| NFL D/ST | 32 of 32 units linked to Sleeper | Reuse the team asset and its existing aliases. Keep individual defenders out of fantasy search. |

The cached Sleeper file had no direct GSIS overlap for those 480 NFL records and no matching ESPN IDs for the 479 with an ESPN ID in the cached nflverse file. Replaying those same files cannot fill the gap. Evaluate a verified ID mapping source and report coverage by provider, season and position. Never join by a name alone. Creating 888 independent assets would still leave the Yahoo links unverified.

Two further checks matter when multiple sources arrive.

- A synthetic call to [create_player](../../backend/app/players/service.py) with an adapter's provider key created a canonical seed. Later resolution reused that seed. Restrict manual creation in adapter-owned namespaces or record and enforce trust separately. Preserve existing stable IDs. No local identity with `players API` provenance was found.
- Comparison reports ambiguous statistical identities. Discovery takes the first research source, and the [NFL catalog lookup](../../backend/app/nfl/service.py) takes a scalar result. Use one resolver for exact, verified, missing and ambiguous matches. Test two statistical IDs on one asset, a name collision, an unresolved player and a D/ST alias. The local data had no duplicate resolved IDs within one provider per asset.

Store the original provider ID and a stable reference to the provider identity on each imported entry. Allow an unresolved entry to occupy a slot. Preserve what was imported when a link is reviewed later. An unresolved entry must never silently turn into an available free agent.

### 3. Separate professional activity, fantasy ownership and scoring

Discovery returned 512 current NBA players. NBA Research returned 499 players with a played game. The other 13 had only DNP records. [Discovery](../../backend/app/players/discovery.py) uses any current-season observation, while [NBA summaries](../../backend/app/nba/service.py) require explicit participation. Neither proves current roster membership. Label the distinction and test DNP-only, stale, injured and historical cases. Preserve rostered players in My Teams even when hidden by a discovery filter.

Professional free agency and fantasy availability are independent. Show a league-specific status only with the selected league, season, snapshot time and sufficient evidence. An athlete absent from one team's roster could be on any other team. A complete roster snapshot can establish absence from those rosters, but waiver and eligibility rules can still be unknown.

The [NFL feed](../../backend/app/nfl/provider.py) includes source PPR points. For [#24](https://github.com/eric99r/RosterIQ/issues/24), apply versioned league rules to the necessary game-level inputs before aggregating. A per-game bonus cannot be reconstructed from a season total. Report missing inputs or unsupported rules. Never infer scoring from a platform or a 10/12-team size.

## Usability and performance

| Observed behavior | Smallest useful change | Verify |
| --- | --- | --- |
| Opening `/#discover` fetched a hidden catalog page and three counts. Pressing Enter on “Skip to main content” changed the route to `#main` and opened Catalog. | Mount catalog data effects only on Catalog. Move focus to the current main region without changing routes. | In Chromium, direct links load no catalog requests. Keyboard navigation preserves the route and filters. |
| [Catalog details](../../frontend/src/PlayerDetails.tsx) always request the NFL catalog link, even for NBA. Discovery has a separate details path with game logs. | Reuse one player detail view and resolver. Keep provider IDs and provenance available in a secondary section. | The same NBA player opens the same logs from Discovery, Catalog and eventually My Teams. |
| Leaving Discovery discards its local filters. [NFL Research](../../frontend/src/NflResearch.tsx) disables season and position changes during refresh. A future team selector will also need to coordinate with pending requests. | Preserve public filters on return. Key requests by screen, sport, season, asset type and selected internal team ID. Ignore late responses. Keep private context out of shared URLs. | Delay a response, switch teams and confirm the visible results and timestamps belong to the new selection. |

### Local measurements

Three sequential HTTP reads per case through the running Linux frontend proxy, including the response body. Times are local observations, not latency targets. The database had 72,354 NFL player logs, 115,515 NBA player logs and 2,128 D/ST logs.

| Request | Median | Range |
| --- | ---: | ---: |
| NFL Discovery, current pool by performance, 20 rows | 1.90 s | 1.84–1.98 s |
| NFL Discovery, name search for Mahomes, one match | 1.33 s | 1.32–1.52 s |
| NBA Discovery, current pool by performance, 20 rows | 1.06 s | 0.99–1.27 s |
| Team defense Discovery by performance, 20 rows | 0.30 s | 0.28–0.33 s |

SQLAlchemy statement tracing counted 21 queries for the one-match NFL search. **19 were import history queries** covering nine scopes. This is a statement count, not a fraction of elapsed time. Discovery also loads the latest observations for 3,175 NFL athletes even for a D/ST request. Name filtering follows grouping in Python. Performance sorting aggregates every candidate before pagination.

First batch the permitted freshness reads and skip athlete observations for D/ST. Then narrow name searches with indexed normalized aliases while still loading all sources for matching identities. For performance sorting, rank candidates using the selected metric and attach full summaries only to the page. Preserve weighted ratios, nulls, deterministic ties and filtering before pagination. Compare results and repeat the timings before considering any new infrastructure.

## Recommended MVP 3 sequence

1. **Profiles and settings** in [#2](https://github.com/eric99r/RosterIQ/issues/2). Add a `profiles` module. Give a league season a unique platform, sport, external league ID and starting year. Scope external team IDs to that league season. Link managed teams to platform accounts separately so two accounts can access the same league without duplicating it. Version the settings and expose configuration gaps. Use synthetic Yahoo NBA, ESPN NFL and Sleeper NFL teams, including repeated external IDs and a season rollover.
2. **Manual import** in [#5](https://github.com/eric99r/RosterIQ/issues/5). Normalize files and future adapters to one versioned input. Preview, validate, resolve identities, then atomically publish a snapshot with its scope, source timestamp, entries and settings version. Keep team-only and league-wide snapshots separate. Test replay, out-of-order imports, rollback and partial failure.
3. **My Teams** in [#6](https://github.com/eric99r/RosterIQ/issues/6). Start with a standalone research option and a team selector. Persist only the selected internal ID. Show configuration gaps, unresolved rows and last successful sync independently. Test switching teams with a delayed response and returning to research on mobile.
4. **Read-only adapters** in [#7](https://github.com/eric99r/RosterIQ/issues/7), [#8](https://github.com/eric99r/RosterIQ/issues/8) and [#9](https://github.com/eric99r/RosterIQ/issues/9). Start with Sleeper to exercise existing NFL and D/ST links. Verify access and identity coverage separately for each platform. Keep file import usable. Confirm actual league settings privately in [#17](https://github.com/eric99r/RosterIQ/issues/17).
5. **Scoring and availability** in [#24](https://github.com/eric99r/RosterIQ/issues/24) and [#25](https://github.com/eric99r/RosterIQ/issues/25). Scoring can start with synthetic settings after #2. Layer league context onto existing research and preserve standalone results. Keep transactions and lineup changes in MVP 4.

## Maintenance as the code changes

- [NBA routes](../../backend/app/nba/router.py) import database and history dependencies from the NFL router. The NBA service also imports NFL refresh exceptions and aggregation. Move shared request dependencies, refresh errors and sport-neutral calculations into shared modules as those paths change. Keep sport-specific rules in their adapters.
- The research routes largely lack declared success schemas in OpenAPI. The React client casts JSON to local TypeScript interfaces. Use Pydantic response models for new profile endpoints and add contracts incrementally when modifying existing endpoints. Keep transport models separate from SQLAlchemy entities.
- The [browser stack](../../compose.e2e.yaml) starts with a disposable database. Several tests branch on available rows and the [NBA comparison case](../../frontend/e2e/comparison.spec.ts) skips when fewer than two exist. Keep empty-state checks and add a deterministic populated fixture pass with no external provider calls. Exercise profile isolation and migrations against disposable PostgreSQL.
- The [README structure section](../../README.md#structure-and-design) still describes a single-screen client and deferred NBA ingestion. Update it when the next module lands. Use GitHub milestones for current work order.

This was a review of code, local data, isolated synthetic examples and targeted browser behavior. It did not validate live fantasy accounts, perform an upstream refresh, run a load test or rerun the full CI suite.
