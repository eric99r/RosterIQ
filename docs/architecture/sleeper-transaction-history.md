# Sleeper transaction history

Choose a connected Sleeper team in **My Teams**, then choose an NFL week and
load transactions. Rows show moves Sleeper reports for that roster. A manual
plan saved in RosterIQ stays separate from the provider's history.

The app uses Sleeper's documented
[`GET /league/{league_id}/transactions/{round}`](https://docs.sleeper.com/#get-transactions)
feed. The saved team determines the league and season. Each request checks
current owner or co-owner evidence, then selects moves involving that roster.
For trades, only that roster's player changes, draft picks and FAAB transfers
are shown. A waiver can be pending, failed or complete. An unfamiliar
provider status appears as **Unknown**. Player names come from the local
Sleeper catalog when available, with a provider ID as the fallback.

The local endpoint is
`GET /api/v1/profiles/sleeper/managed-teams/{id}/transactions?week=11`.
It accepts weeks 1–18, with optional `limit` and `offset` pagination after
scoping to the saved team. Results are ordered by provider update time, or
creation time when no update time is available. The response records when
the app fetched the page. An empty week, provider error, and revoked roster
ownership produce distinct states.

The endpoint uses a read-through view, so Sleeper remains the source of
transaction outcomes. It does not persist provider payloads or expose creator
IDs or raw notes. The feed covers Sleeper NFL. Lineup edits, other platforms,
and transaction submission are outside this view.
