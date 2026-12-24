# ESPN NFL integration

ESPN does not publish a supported third-party Fantasy OAuth or fantasy league
API contract. The connector uses the community-documented read-only v3 routes
and validates the returned data before creating a snapshot. ESPN can change
their endpoint, permissions or data shape. The existing manual roster JSON
import remains available.

## Connect teams

In **My Teams → Connect ESPN**, choose one of two access modes.

- **Publicly viewable league**. Find the numeric league ID in your ESPN team
  page URL, supply the NFL season and select your own team. Preview the entire
  league and synchronize it. **Find my other ESPN leagues** uses the selected
  team's single public owner identifier to read the account's exposed NFL
  team preferences for that season. It checks each league and matching owner
  before listing it as accessible. A public selection is self-reported.
- **Signed-in account**. Sign in directly at ESPN Fantasy in your own browser.
  Go to the ESPN page's developer tools and select Application/Storage →
  Cookies. Copy the established `espn_s2` and `SWID` values into the ignored
  repository-root `.env` as `ESPN_S2` and `ESPN_SWID` (see
  `.env.example`). Restart the API with `docker compose up -d api`.
  In My Teams choose **Find my ESPN teams**. One backend session can discover
  multiple NFL teams, including private leagues. It verifies ownership before
  preview or synchronization. League ID lookup also works with a configured
  session. Refresh each saved team independently.

Only a commissioner can make a private league publicly viewable using ESPN's
[league visibility setting](https://support.espn.com/hc/en-us/articles/360000991871-Making-a-Private-League-Viewable-to-the-Public).
That option allows non-members to view the league office, standings and team
pages while keeping join permissions separate. Choose the access mode that
fits your league. See ESPN's [league ID guidance](https://support.espn.com/hc/en-us/articles/4669614193556-League-ID).

ESPN session cookies are sensitive credentials. Keep them in the local
backend environment. They are never returned through profile/status endpoints
or copied into browser storage, logs, test fixtures or Git. A cookie expiry or
authentication error leaves the previous roster visible. Replace expired
cookies from your own signed-in browser and restart the API. ESPN login,
password entry and any MFA remain on ESPN's website.

Both access modes share the same snapshot pipeline. When ESPN supplies one
valid owner UUID, the application uses a stable SHA-256 owner identifier instead
of exposing the raw SWID. A later authenticated sync of that owner uses the
same account and team IDs. Public teams with ambiguous owners use a team-scoped
self-reported profile and require manual team selection.

## Supported source fields

The `mSettings`, `mTeam` and `mRoster` views are retrieved in one bounded
GET to the fixed `lm-api-reads.fantasy.espn.com` host. The adapter requires the
selected league and season, exact league size, unique team IDs and all roster
entries. Player IDs, whole-team D/ST, observed slots, provided eligibility and
injury status are preserved. The ESPN scoring period is recorded separately
from the successful retrieval time. ESPN's numeric scoring stat IDs and weights
are retained, including explicit points overrides where the response supplies
them. Missing override definitions remain an explicit configuration gap.
Supported weekly/season acquisition limits, game-start locks, waiver rules,
budget spent and additions are captured only where supplied. Unknown slot codes
are preserved. The availability view uses `kona_player_info` with a verified
FA or waiver filter, standard offensive fantasy slots, K and D/ST, and checks
every returned status and ownership field. Individual defensive player search
is excluded; an IDP roster slot, if present in an actual league, is retained as
observed roster evidence.

`fan.api.espn.com/apis/v2/fans/{SWID}` is the separate community-observed team
preference route. The adapter reads only the selected public owner or configured
signed-in account's matching-season NFL preferences. It does not follow any
provider-supplied URLs. Each candidate is verified through the league endpoint.
Authentication-required or unavailable leagues appear in the list with their
access status. The user can import each accessible team under the same owner.
The two fixed hosts use bounded GET requests, reject redirects and sanitize
errors. A session cookie is sent only in signed-in account mode.

The [espn-api football adapter](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/league.py),
[slot and franchise enums](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/constant.py),
[community player-pool reference](https://github.com/pseudo-r/Public-ESPN-Fantasy-API/blob/main/docs/players.md)
and [fan-profile discovery example](https://github.com/CollinK23/nflgm/blob/main/backend/api/api.py)
describe the observed fields. These community sources provide compatibility
evidence; they are not an official ESPN contract.

## Public identity mapping

Before importing ESPN rosters, enrich existing canonical NFL identities using
the public Sleeper catalog and nflverse players CSV already cached by the NFL
imports. Run the preview and apply commands separately:

```shell
docker compose exec api python -m app.nfl.espn_identity_import
docker compose exec api python -m app.nfl.espn_identity_import --apply
```

The adapter uses exact ESPN IDs from those public sources and rejects duplicate
or contradictory GSIS/Sleeper evidence. It links existing athletes and team
defense assets only. Re-run after updating the cached public NFL catalog and
stats. No private roster creates or alters a public identity mapping. Unmatched
players remain visible in the private snapshot.

## API and verification

All routes are under `/api/v1/profiles/espn`:

| Method and resource | Purpose |
| --- | --- |
| GET /status | Whether private-session configuration is present |
| POST /teams | Discover a league's selectable teams |
| POST /account-teams | Discover related public or signed-in NFL teams |
| POST /preview | Validate full league data and identity coverage |
| POST /sync | Publish an immutable complete roster snapshot |
| POST /managed-teams/{managed_id}/sync | Refresh an existing team |
| GET /managed-teams/{managed_id}/availability | Paginated FA or W observations |

League and team IDs are strings, paired with a season and access mode. Provider
failures and incomplete or rate-limited responses retain the last complete
snapshot and create a scoped failed attempt for an existing managed team.
Migration 0015 adds an optional scoring period. Older manual, Sleeper and
Yahoo fingerprints remain compatible.

Synthetic fixtures test public/private reads, ambiguous or unauthorized
selection, account-level discovery, multi-league account linkage, roster
normalization, availability, rate limits and identity conflicts. Ordinary CI
makes no ESPN requests. Live verification is performed separately.
