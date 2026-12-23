# League seasons and managed fantasy teams (RIQ-02)

Issue [#2](https://github.com/eric99r/RosterIQ/issues/2) introduces local fantasy
profiles so the league context can be referenced by roster imports, research
and scoring. The public sports research APIs continue to work independently.

## Relationships

```mermaid
erDiagram
  PLATFORM_ACCOUNT ||--o{ MANAGED_TEAM : manages
  FANTASY_TEAM ||--o{ MANAGED_TEAM : assignment
  LEAGUE_SEASON ||--o{ FANTASY_TEAM : contains
  LEAGUE_SEASON ||--|{ LEAGUE_SETTINGS_VERSION : versions
```

| Record | Stable source identity |
| --- | --- |
| Platform account | Platform and opaque account ID |
| League season | Platform, sport, external league ID and starting year |
| Fantasy team | Internal league season ID and external team ID |
| Managed team | Internal account ID and internal fantasy team ID |
| Settings version | Internal league season ID and version number |

All records have internal UUID primary keys. The composite unique constraints
protect these identities across concurrent requests. An account can manage
multiple teams and two accounts can share a fantasy team in the same league.
A new season creates a separate league season even when the provider reuses an
external ID. Validation rejects account and league platform mismatches.

This is similar to a Spring service with JPA entities and DTOs. SQLAlchemy
models manage the relational identities and Pydantic validates the request
documents. The service flushes the parent record and commits the initial
settings together. Future settings versions are appended under a row lock on
the league season. A retry with the same current settings returns the current
version. An older settings version remains readable after updates.

## Settings

A version contains a validated JSON document. Rule shapes vary by sport and
platform, so the relational identities are stable while rules can evolve.
Unknown values are `null` (or omitted on input). Empty collections explicitly
report a known empty set of rules. These fields are represented by the contract:

- League size and scoring format (points, categories or rotisserie).
- Points weights, with explicit zero or null values. NFL reception weight
  can represent standard (0), half-PPR (0.5), or PPR (1).
- Scoring modifiers with named rules and structured provider parameters.
- Category names and direction. Lower is better for turnovers.
- Roster slots by kind, count and eligible positions. An empty eligibility
  list on a non-starter slot denotes no position restriction.
- Lineup lock and waiver modes with provider rule details.
- Weekly and season add limits. A null limit is unknown. An explicit
  `{"maximum": null}` represents unlimited. Zero represents no adds.

The API returns `configuration_complete` and field paths in
`missing_settings` based on the required settings sections and values.
The flag establishes that these sections have been supplied. Calculating fantasy
results requires validation of actual scoring inputs and modifiers in #24.
League availability also needs roster snapshot evidence under #5 and #25.

Publishing settings takes a complete snapshot of the rules currently known.
Omitted fields in that snapshot are unknown; the operation is not a partial
patch. Preserve fields when performing an edit. Version ordering describes
when settings were recorded locally. Future imports can additionally store
provider timestamps on their snapshots.

## HTTP API

The local Swagger UI at http://localhost:8000/docs includes all schemas under
the **fantasy profiles** tag. Routes are under `/api/v1/profiles`.

| Method | Path | Purpose |
| --- | --- | --- |
| POST, GET | /accounts | Create or list account metadata |
| GET | /accounts/{account_id} | Retrieve account metadata |
| POST, GET | /league-seasons | Create or list league seasons |
| GET | /league-seasons/{league_id} | Retrieve league and current settings |
| POST, GET | /league-seasons/{league_id}/settings | Publish a settings version or list history |
| GET | /league-seasons/{league_id}/settings/{version} | Retrieve a historical settings version |
| POST, GET | /managed-teams | Register or list the user's managed teams |
| GET | /managed-teams/{managed_id} | Retrieve team, account and league context |

List endpoints support limit and offset. League filters include platform,
sport and season; managed teams also support account and league-season IDs.
Successful creates return 201 with a Location header. Repeated account, league
or managed-team creates return 409. Repeated identical current settings return
200 with the same version. No duplicate records are created.

### Synthetic example

Create an account using `POST /accounts`:

```json
{"platform":"sleeper","external_account_id":"example-account","display_name":"Example"}
```

Create a league season with partial settings using `POST /league-seasons`:

```json
{
  "platform": "sleeper",
  "sport": "NFL",
  "external_league_id": "example-league",
  "season": 2026,
  "name": "Example league",
  "settings": {
    "league_size": 12,
    "scoring_format": "points",
    "scoring_weights": {"receptions": 0.5, "passing_tds": 4}
  }
}
```

Use the returned internal UUIDs with `POST /managed-teams`:

```json
{
  "account_id": "<account UUID>",
  "league_season_id": "<league UUID>",
  "external_team_id": "example-team",
  "name": "Example roster"
}
```

The synthetic settings remain incomplete because roster eligibility, scoring
modifiers, lineup locks, waivers and transaction rules are absent. For complete
synthetic examples, see `backend/tests/test_profiles.py`.

## Privacy and next steps

The current deployment binds to local loopback and operates as a single-user
workspace. The profile API stores external account identifiers and display
names. Provider credentials, OAuth tokens and cookies are outside these
contracts. Do not include personal identifiers in public research queries,
fixtures or GitHub issues. Profile data resides in its own tables and the public
import history and discovery routes continue to expose only public research.

Migration 0011 adds five tables. The downgrade removes profile tables and
their data, so perform downgrade tests only on disposable databases. Existing
catalog and statistics tables retain their schema.

The roster snapshot format and imports arrive in #5 and the My Teams interface
in #6. Provider-specific connections and actual league settings follow in
#7, #8, #9 and #17.
