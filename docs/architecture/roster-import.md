# Manual roster snapshots and My Teams (RIQ-05 and RIQ-06)

Open [My Teams](http://localhost:3000/#teams). Choose **Import roster**, then
select a JSON file or choose a demo roster and **Preview demo**. Review player
identity links, counts and missing settings. **Apply roster** saves the
snapshot and selects the imported team. Demo files contain synthetic league and
account information, and applying them creates ordinary saved demo profiles.
Preview alone is read-only.

Three downloadable examples are available in the app and in
`frontend/public/examples/` (Yahoo NBA, ESPN NFL and Sleeper NFL).
They deliberately contain incomplete settings and unresolved players.
The Sleeper example includes public provider IDs for Adam Trautman and KC D/ST;
match coverage depends on the local catalog. Demo timestamps are fixed so stale
coverage can be demonstrated.

## Version 1 exchange format

A document contains the following fields.

| Field | Meaning |
| --- | --- |
| schema_version | 1 |
| account | Platform account metadata using the profile API contract |
| league | Platform, sport, external league ID, starting-year season, name and known settings snapshot |
| managed_external_team_id | External ID of the user's managed team |
| source_as_of | Timezone-aware source timestamp, converted to UTC |
| scope | `team` or `league` |
| complete | Explicit true for a publishable file |
| teams | Included team IDs, names and complete lists of occupied roster slots |

Each roster entry records the platform's player ID (a string), imported name,
asset type (ATHLETE or TEAM_DEFENSE), slot label, slot kind (starter, bench,
injured, taxi or other), positive slot index, eligible positions and optional
status. A null eligibility list means unknown. A known roster slot definition
constrains the allowed slot label, kind and index. Explicit empty entry lists
represent imported empty rosters.

The team scope must contain only the managed team. The league scope requires
a known league size and exactly that many distinct team rosters. Both reject
duplicates and incomplete snapshots. A league-wide file provides ownership
coverage for its source timestamp. Player identity gaps and waiver rules still
need to be evaluated before claiming availability (#25).

## Preview and publication

The preview validates the document and checks exact provider IDs against the
existing identities. Duplicate canonical athletes and asset type conflicts
are rejected. Names are display attributes. Unmatched roster identities stay
private with their original platform IDs, rather than creating public catalog
rows. A later verified provider identity can be linked on read; the original
asset ID at import is retained for auditing.

The service creates or reuses the account, league season, fantasy team and
managed relationship inside the same transaction as the immutable snapshot,
its team memberships, entries, settings version and successful import attempt.
A normalized SHA-256 document fingerprint makes the exact file idempotent,
including reordered team/player lists. A repeat returns the original snapshot.
Older snapshots are rejected after a more recent snapshot for the managed
team. Conflicting settings from older or simultaneous league snapshots are
also rejected. Versioned settings remain reusable for historical scoring.

The private import attempt table records successful and failed application
attempts for an existing managed team. A failed transaction rolls back
profile and roster changes, records a sanitized failure message when possible,
and retains the previous good snapshot. Files rejected in read-only preview
do not become sync attempts. Import status and original source time are separate.

## CLI and API

Use Docker Compose while the local app is running. This copies a synthetic
example into the API container and previews it. Add `--apply` only when ready
to save a demo profile.

```sh
docker compose cp ./frontend/public/examples/roster-sleeper.json api:/tmp/roster-example.json
docker compose exec api python -m app.profiles.roster_import --file /tmp/roster-example.json
docker compose exec api python -m app.profiles.roster_import --file /tmp/roster-example.json --apply
```

The CLI reports validation paths without echoing arbitrary input values,
resolved and unresolved row counts, and the applied snapshot ID. Use the same
version 1 format for a real league file. Keep personal files outside Git.

| Method | Route under /api/v1/profiles |
| --- | --- |
| POST | /roster-imports/preview |
| POST | /roster-imports/apply |
| GET | /managed-teams/{id}/roster |
| GET | /managed-teams/{id}/roster/snapshots |
| GET | /managed-teams/{id}/roster/snapshots/{snapshot_id} |

The last three routes are scoped to a managed team. The roster response
includes only that team's imported entries, the matching settings version,
ownership coverage and private last attempt. Complete league snapshots retain
all participating teams in the database for future availability calculations.

## UI and portability

My Teams lists managed profiles with platform, sport, season, league size,
settings status and account label. Selection uses an internal managed-team UUID
saved in browser storage. The roster request is cancelled on team changes;
late responses cannot replace a newer team's roster. A successful empty roster,
no snapshot and an unavailable API have distinct states. Source data older
than 24 hours is labeled stale. Private data is kept out of shareable research
URLs and the public discovery and import-history APIs.

Migration 0012 adds four private tables and preserves the public catalog and
game logs. Foreign keys protect referenced identities and settings versions.
CI's populated browser run imports the three demo rosters only in the
disposable database, checks the persistent selector and confirms mobile
layout. The local development database can stay free of demo profiles until
the user applies an example.
