# Yahoo NBA connection and synchronization

## Yahoo application approval

As of December 23, 2026, Yahoo reviews Fantasy Sports API access requests,
including personal projects. The [application form](https://sports.yahoo.com/developer/access/)
requires a description of the product, data needs, intended audience and
estimated users. The [developer portal](https://sports.yahoo.com/developer/)
describes the approval process and attribution requirement. Request read access.
Review the agreement provided by Yahoo before enabling live data access.

For RosterIQ, describe the actual project as a personal, local NFL/NBA fantasy
analytics learning application. Yahoo is used for the authorized NBA league,
roster membership, positions, league rules and free agent/waiver availability.
The initial audience is the project's owner. Supply your own contact information
and any URL or app details requested by Yahoo. Approval is independent of
creating OAuth credentials in Yahoo Developer Network. OAuth can succeed while
the Fantasy Sports resource endpoints still deny access.

The current application form states that write access is unavailable. See the
[fantasy action capability review](fantasy-action-capabilities.md) for the
manual handoff and the distinction between documented operations and the
connection's approved scope.

After approval, configure the approved Yahoo client and exact registered
callback URI using the variables in `.env.example`. Copy them to the ignored
`.env` at the repository root for Compose. Keep the client secret and encryption
key local. Generate the Fernet key once using the project's Python environment:

```shell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set `YAHOO_TOKEN_KEY` to the generated value. Retain the same key across
restarts and protect it alongside the database backup. Set
`YAHOO_CLIENT_ID`, `YAHOO_CLIENT_SECRET`, and `YAHOO_REDIRECT_URI`.
The callback path is `/api/v1/profiles/yahoo/callback` on the frontend origin.
For example, if Yahoo accepts a local HTTP loopback callback, use
`http://localhost:3000/api/v1/profiles/yahoo/callback` and visit RosterIQ at
that same origin. Register the exact URI with Yahoo. If Yahoo requires an
HTTPS domain, use an approved, privately accessible HTTPS deployment of the
same frontend origin with the callback path routed to the API. Localhost
acceptance has not been verified with an approved app. Avoid exposing the
single-user development API to the public internet.

Run `docker compose up -d --build` and open **My Teams → Connect Yahoo**.
Choose **Authorize Yahoo account** and consent in Yahoo's own browser page.
After the callback, select the account and NBA season, find teams, preview
coverage and choose **Connect & sync Yahoo**. **Sync Yahoo** refreshes the
saved team, while **League availability** fetches a page of free agents or
players on waivers. Disconnect removes the stored connection credentials.
The local roster history remains visible. Yahoo-side consent can be revoked
through Yahoo account settings.

## OAuth and security model

The [Yahoo server-side OAuth flow](https://developer.yahoo.com/oauth2/guide/flows_authcode/)
uses the authorization code grant. RosterIQ requests `fspt-r` read access.
The callback validates a random browser-bound HttpOnly cookie and the
corresponding hashed, expiring, single-use state row before token exchange.
The backend exchanges the code using the client secret, identifies the
authorized fantasy user through the logged-in user resource and encrypts the
access/refresh tokens with Fernet before persistence. A refresh token can rotate,
so refresh runs under a row lock and commits the replacement immediately.
An invalidated refresh grant marks the connection for reauthorization.
Credential values are absent from profile and status responses. Callback query
strings are omitted from the local proxy and API access logs. TLS is required
for remote callback URIs. The API uses bounded HTTPS requests and refuses
redirects.

## Read endpoints

All routes are under `/api/v1/profiles/yahoo`.

| Method and resource | Purpose |
| --- | --- |
| GET /status | Configuration and connection status |
| POST /authorize | Begin browser authorization |
| GET /callback | Consume state and complete authorization |
| POST /accounts/{account_id}/disconnect | Remove stored local connection tokens |
| POST /teams | Discover teams for an authorized account and NBA season |
| POST /preview | Validate full league roster and identity links |
| POST /sync | Fetch again and publish the immutable snapshot |
| POST /managed-teams/{managed_id}/sync | Refresh a saved team |
| GET /managed-teams/{managed_id}/availability | Fetch league-scoped FA or W player page |
| GET /managed-teams/{managed_id}/transactions | Read recent completed roster moves |

The team discovery request uses `account_id` (internal UUID) and `season`
(starting year). Preview and sync add `league_key`, `team_key`, and optionally
`roster_date`. The provider selects the roster date for every team consistently.
By default a completed season uses its reported end date, and an active season
uses the current UTC date. The snapshot stores the roster date separately from
the completed fetch time. Availability accepts `status=FA|W` and `offset`
and is a separate live, paginated observation. An absent player in a page does
not establish roster ownership or availability.

Transaction history rechecks that the authorized Yahoo account manages the
saved team for that season. It requests up to 25 recent records from Yahoo's
team-filtered Transactions collection, and includes successful adds, drops,
waiver acquisitions, and trades with an explicit player move involving the
selected team. The count describes this response. Yahoo's documented count
filter bounds the fetch, so there is no season-wide total or next page. Pending
claims, pending trades, and lineup changes are outside this view. Provider notes
and counterparty details are omitted. The feed is fetched on demand and the
response uses `Cache-Control: no-store`. Coverage is verified with synthetic
responses pending live Yahoo access.

The [Fantasy Sports API documentation](https://sports.yahoo.com/developer/docs/)
describes user-scoped games/teams, league settings, date-specific rosters,
player IDs, eligibility and league player status filters. RosterIQ uses the
native XML response and a safe bounded XML parser. Season-specific league and
team keys identify the selected team. Stable numeric player IDs are resolved
through `yahoo:nba` mappings. Unmatched IDs remain visible and require verified
identity mapping; no private roster data creates public identities.

Settings preserve Yahoo category labels with their native stat IDs, scoring
weights for known points formats, repeated roster slots, eligibility, waiver
priority and available move limits. Unsupported scoring modes, scoring bonuses,
unreported locks and ambiguous limits remain explicit gaps. The integration
rejects incomplete or inconsistent league roster payloads. Failure or rate
limiting records a private attempt for an existing managed team and retains the
last successful snapshot. No provider call runs in ordinary CI.

Migration 0014 adds encrypted connection credentials, expiring authorization
state and an optional roster date. Manual and Sleeper snapshot replay hashes
remain compatible. Tests use synthetic representative Yahoo XML, simulated
token grants, callback expiry/replay, rotation, source mapping and partial
response failures. Real account verification requires app approval and the
owner's browser consent.
