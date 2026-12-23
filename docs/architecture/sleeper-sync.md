# Sleeper league synchronization

RIQ-07 uses the existing profile and roster snapshot model. Provider-specific
HTTP and normalization live in `app/providers/sleeper_league.py`. The
`app/profiles/sleeper_sync.py` module handles discovery, selection and refresh
through the existing profile API and transactional snapshot service.

## Workflow

All routes are POST under `/api/v1/profiles/sleeper`.

| Route | Request | Purpose |
| --- | --- | --- |
| /leagues | user (username or ID) and/or league_id, season | Find NFL leagues |
| /teams | league_id, season, optional user_id | Select a roster and associated owner or co-owner |
| /preview | league_id, season, roster_id, user_id | Validate all rosters and preview identity coverage |
| /sync | Same selection | Fetch again and publish a new immutable snapshot |
| /managed-teams/{id}/sync | Internal managed-team UUID | Refresh the saved selection |

The public [Sleeper API](https://docs.sleeper.com/) supplies account, league,
roster and league-user records. Roster owner and co-owner IDs determine
team membership independently of the commissioner role. Numeric league and
user IDs are kept as strings. League size, season, sport, distinct team IDs
and explicit player membership must agree before publication. Synchronization
is manual and uses bounded requests with a timeout. Rate limits and network
failures return sanitized API errors. Existing managed teams record a private
failed attempt and retain their last successful snapshot. A failed initial
connection creates no profile or snapshot. Discovery and preview are read-only.

## Source evidence

- Keep Sleeper scoring keys and values exactly as provided, including scoring
  bonuses. Scoring calculations are subsequent work. Missing lineup-lock
  modes and transaction limits remain unknown.
- Count repeated configured positions, preserve starter order and empty starter
  slots, and map DEF to whole-team D/ST. Flex eligibility follows the
  [Sleeper roster position definitions](https://support.sleeper.com/en/articles/4172355-how-can-i-add-additional-roster-positions).
- Preserve all explicitly reported roster members even when a roster exceeds
  capacity. Sleeper [permits over-capacity rosters](https://support.sleeper.com/en/articles/3956140-can-a-team-go-over-the-roster-limit).
  Unknown assignment is represented by UNASSIGNED. The manual JSON validator
  remains strict about configured slot capacity.
- Resolve player IDs against canonical provider identities. Use the local
  cached player catalog for names and eligibility when available, without
  downloading the entire catalog for every refresh. Unknown IDs remain
  unresolved and visible. Private roster data never seeds public identities.
- Record waiver priority, budget used and moves per team when supplied.
  Sleeper [supports FAAB](https://support.sleeper.com/en/articles/1876040-how-does-faab-bidding-work),
  including budget adjustments, so remaining budget cannot be derived reliably
  from the initial budget and spending alone.
- Record successful retrieval time as source_as_of. Separate provider responses
  represent the observed league during retrieval.

Migration 0013 adds source provenance to snapshots and attempts, plus nullable
waiver state to snapshot teams. Legacy snapshots default to manual and retain
their original replay fingerprints. Provider calls are mocked with anonymized
response fixtures in ordinary tests. The local single-user application stores
profile information in its database and provides no external write operations.
