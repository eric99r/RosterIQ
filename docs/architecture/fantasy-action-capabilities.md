# Fantasy action capabilities

Reviewed December 25, 2026 for [RIQ-25](https://github.com/eric99r/RosterIQ/issues/26).
The MVP 4 design uses a read-only decision preview followed by manual handoff
to the provider. Provider documentation and permission to use its write
interface are independent gates.

## Capability matrix

| Action | Yahoo NBA developer reference | ESPN NFL | Sleeper NFL | RosterIQ delivery |
| --- | --- | --- | --- | --- |
| Change lineup | Documents a roster update for a specific NBA date | First-party lineup controls. No authorized integration write contract verified | Public API is read-only | Manual handoff |
| Claim a player on waivers | Documents a transaction that can create a pending claim, with a budget bid where applicable | First-party waiver claims. No authorized integration write contract verified | Public API is read-only | Manual handoff |
| Add or drop a player | Documents add, drop, and combined add/drop transactions | First-party roster moves. No authorized integration write contract verified | Public API is read-only | Manual handoff |
| Propose or respond to a trade | Documents proposals and updates to pending trades | First-party proposals and responses. No authorized integration write contract verified | Public API is read-only | Manual handoff |

**Yahoo NBA.** The API reference describes Fantasy Sports Read/Write app
registration and OAuth authorization for private resources. It documents
`PUT` on a team roster for position changes and `POST` on league transactions
for acquisitions, drops, and trade proposals. A pending transaction can have its
own resource and state. The current application form explicitly says write
access is unavailable. RosterIQ requests read scope `fspt-r`. A future write
pilot needs an approved write grant, fresh user consent, and verified authority
for the target team. Use the currently approved scope and terms from Yahoo if
that becomes available. [Developer reference](https://sports.yahoo.com/developer/docs/),
[current access form](https://sports.yahoo.com/developer/access/).

**ESPN NFL.** ESPN describes lineup changes, acquisitions, and trade responses
in its own site and app. The reviewed official material establishes no
authorized third-party write interface for these actions. The existing connector's
public league reads and signed-in account reads establish roster context.
Commissioner privileges in ESPN apply inside ESPN. [Lineup controls](https://support.espn.com/hc/en-us/articles/360000070892-Setting-Your-Lineup),
[waiver claims](https://support.espn.com/hc/en-us/articles/360000071352-Claim-a-Player-Off-Waivers),
[trade offers](https://support.espn.com/hc/en-us/articles/115003850391-Proposing-and-Accepting-Trade-Offers).

**Sleeper NFL.** Sleeper describes its public API as read-only. Its
transactions resource retrieves activity including trades and waivers.
Sleeper's own app has league-specific waiver settings and supports players,
draft picks, and budget in trades. [Public API](https://docs.sleeper.com/),
[waiver types](https://support.sleeper.com/en/articles/1876041-what-types-of-waivers-do-you-support),
[trades](https://support.sleeper.com/en/articles/3188802-how-to-trade).

## Manual handoff

Show the managed team, league, season, players, roster impact, and the evidence
timestamp. Include the lineup date or scoring period and any relevant lock,
position, roster-capacity, acquisition-limit, waiver, or trade rules. Flag
unknowns and give the user a way to verify them in the provider. A proposal
with conflicting identity, ownership, or eligibility can still explain the
gap. It needs corrected evidence before it can describe the proposed move as
eligible.

| Platform | Where the manager completes the action |
| --- | --- |
| Yahoo NBA | Open the league in Yahoo Fantasy. Select the team roster for a lineup change or use the player pool and league transaction screens for roster moves. Confirm the NBA date, waiver budget or priority, and trade review terms there. |
| ESPN NFL | Open the team in ESPN Fantasy. Use Roster for lineup changes, Players for acquisitions, and the league's trade screen for offers. Review the actual lock period and any required drop before confirming. |
| Sleeper NFL | Open the league in Sleeper. Use Team to set the lineup, the player pool for acquisitions and claims, and Trade for offers. Review the league's waiver window, budget and trade review settings before confirming. |

Opening a provider or displaying instructions leaves the action in
`not_submitted` state. For an action completed elsewhere, a subsequent roster
sync can show the observed result. Roster membership alone cannot establish
the provenance of a pending claim, counteroffer, or trade. Show the provider's
transaction record when available. [Yahoo roster controls](https://help.yahoo.com/kb/fantasy-basketball/roster-lineup-management-yahoo-fantasy-sln22673.html),
[Yahoo waiver rules](https://help.yahoo.com/kb/fantasy-basketball/sln24316.html),
[ESPN app help](https://support.espn.com/hc/en-us/articles/47079289156628-ESPN-Fantasy-App-and-Alerts).

## Requirements for a future approved writer

- Check the provider's current approval and OAuth permissions and the user's
  authority for the exact account, league, season, team, and action. Bind one
  explicit confirmation to the precise preview. Refresh evidence immediately
  before sending. Expiry, a changed bid, ownership, a new lock, or a changed
  roster impact invalidates the confirmation.
- Give each confirmed action a durable local request ID and store its exact
  parameters and result before allowing another attempt. Deduplicate repeat
  clicks and equivalent retries against that ID. The reviewed Yahoo material
  establishes resource IDs for reconciliation. Provider-side idempotency keys
  remain unverified.
- If a response is lost or the provider returns an ambiguous failure after
  receiving the request, mark the outcome unknown. Use the provider's
  transaction ID when one was captured. For Yahoo, query a known transaction
  or the team-scoped waiver or pending-trade list. Verify the target date's
  roster for a lineup update. An ambiguous or delayed lookup needs manual
  review before any further attempt.
- Keep provider-accepted and provider-completed states distinct. A claim may
  lose when waivers process. A trade can require counterparty acceptance and
  league review. Reconcile unexpected results from provider evidence. Treat
  a combined add/drop as one request when the documented provider operation
  supports it.
- Show scope/permission failures as authorization or manual-handoff states.
  Show locked players, position conflicts, budget limits, and provider
  validation errors as reasons to refresh or revise. For rate limits and
  transient failures, retry eligible read/reconciliation requests with backoff.
  A write with an uncertain outcome enters reconciliation.

## Contract and examples

[Capability contract v1](fantasy-actions/capabilities.v1.json) records evidence
and the current delivery decision per action. Consumers match platform, sport,
and action. A combination outside the matrix is unreviewed and has no submission
route. [Synthetic handoff fixtures](fantasy-actions/handoff-fixtures.v1.json)
cover the current gate, including a waiver bid of zero, combined add/drop,
an unverified waiver budget, and a trade proposal. The fixture format describes
internal decisions. Provider request bodies and credentials are outside it.

This review exercised documentation and fixture validation. Live transaction
testing remains outside the review.
