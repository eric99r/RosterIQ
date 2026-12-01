# Import history and freshness — RIQ-03

## Transaction boundaries

The CLI creates a committed `import_runs` row before fetching or reading a file.
Snapshot metadata is committed next, before catalog changes begin. A successful
catalog import and its succeeded marker commit in one transaction. On failure,
the catalog transaction rolls back and a separate session records the failed run.
The previous successful catalog remains available. This is analogous to a small
independent audit transaction around a Spring transactional application service.

`app.providers.sleeper.import_catalog` remains a lower-level operation for tests
and composition. `app.imports.sleeper.run_import` is the tracked entry point used
by the CLI. Calling the lower-level function directly does not create audit rows.
Its optional `commit=False` lets the caller include the success marker atomically.

No worker, queue, Redis, background process, or public import-write endpoint was
introduced. Run one importer at a time as before. History records attempts, not
unique snapshots: a repeated import creates another run but does not duplicate
catalog records. `rows_written` counts processed upserts, not newly inserted rows.
Skipped defenses are reported separately and do not make this player-only dataset
partial. The future roster importer must preserve defenses as typed assets.

## API

- `GET /api/v1/imports/runs?source=sleeper&dataset=players&scope=NFL&limit=20&offset=0`
- `GET /api/v1/imports/runs/{run_id}`
- `GET /api/v1/imports/freshness?source=sleeper&dataset=players&scope=NFL`

List order is newest start time first, with UUID tie-breaking. Filters match exact
scope values. Pagination uses limits 1–100. An unknown run returns 404; an unknown
scope returns empty history and unknown freshness. This is independent of process
health: a ready API can still serve stale imported data.

## Timestamp semantics

All API times are UTC. `started_at`/`ended_at` describe local processing.
`source_as_of` is reserved for a trustworthy provider timestamp and stays null for
Sleeper's catalog. `fetched_at` records our successful network retrieval.
`snapshot_at` is file modification time for diagnostics, never proof of source age.
`snapshot_sha256` hashes canonical JSON content to associate cache replays with a
previous successful fetch of that content; it is not a provider signature.

Fetch mode is network, cache, or file; pending means the loader failed or stopped
before it could report its actual mode. A cache/file replay inherits fetched time
only from matching successful history in the same source/dataset/scope. An older
snapshot without known history has unknown freshness, even when its file was just
copied or touched. Replaying cached data does not reset its age to import completion.

Freshness uses the last fully successful run's source-as-of or fetched timestamp.
It reports fresh through 24 hours, stale thereafter, or unknown without reliable
time (including future timestamps). This initial threshold is a catalog policy,
not a universal promise for future statistical feeds. The API includes the threshold
and age. Latest attempt and last success are separate: a failed or partial attempt
does not replace the last successful freshness record. Older pre-feature catalog
imports are not retroactively invented as successful history.

## Failure and interruption

Exception text, source payloads, paths, URLs, SQL parameters, and credentials are
never written into error summaries or printed by the CLI. Summaries use fixed
messages. Ctrl+C/SystemExit records interruption when the database remains available.
If a process is killed or the database is unavailable, the durable started row can
remain running. Reads expose `effective_status=interrupted` after one hour, while
retaining stored status and null end time. This is an age-based suspicion, not proof
of a process death; no background reaper or heartbeat is claimed.

The status model and read API support partial runs for future adapters. The current
Sleeper import is all-or-nothing and never commits a partial catalog. Database
unavailability before run creation cannot itself be recorded in that database;
the CLI returns a sanitized database failure. A failure during final commit may
require checking history before retrying, as with any uncertain database commit.

## Migration and verification

Revision `0003` only adds import history; it never changes player or identity rows.
Downgrade drops history, not catalog data. Export history before downgrading if it
matters. Tests cover metadata preservation after rollback, repeated/cached/file
imports, failed fetches, CLI sanitization, partial and interrupted visibility,
pagination, freshness, and a populated migration round trip on disposable PostgreSQL.
