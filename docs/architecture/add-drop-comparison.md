# League add/drop comparison

In **My Teams**, check the current provider pages, select a matched free agent
or waiver candidate, and choose the starter or bench player whose slot would
be vacated. Optional dates apply to both players and include the endpoints.

The comparison pins the current roster snapshot and its settings version. It
checks the provider page again and requires an affirmative free-agent or waiver
status. This is supported for connected ESPN and Yahoo leagues with a fresh
league-wide snapshot. Sleeper ownership is available, while its connector has
no free-agent or waiver-status evidence for this workflow. A stale, incomplete,
or unavailable source blocks the comparison. Reload the player list if a
candidate disappears from that provider page.

The roster check addresses a one-for-one replacement. In NBA leagues it can
find a fit by moving eligible players between active, utility, or bench slots.
The preview checks the saved slot capacity and provider eligibility. It checks
weekly and season add limits where known, and reports waiver priority or budget
evidence where available. A confirmed mismatch or exhausted limit blocks the
comparison. A missing rule, weekly acquisition usage, or pending waiver outcome
appears under **Review**. The provider applies its live roster and lineup rules
when the manager completes the move.

## NBA replacement rankings

After checking candidates and selecting a player to drop, choose **Rank NBA
replacements**. The ranking shares one provider availability check across
the current candidate page. It uses the chosen dates and the saved league
settings. Edit your category priorities in **League settings**, or leave them
empty to use all scored categories.

Counting categories compare each player's observed per-game average. FG% and
FT% use the change in combined roster makes and attempts over the sample.
Fewer turnovers improve the category. Rankings count priority categories
improved minus those worsened. Ties favor more improvements, then player name.
A blocked move, unverified slot fit, or missing priority data leaves the
candidate unranked. Check waiver terms and current lineup locks in the fantasy
app. The displayed lineup changes describe slot eligibility at the saved
snapshot. Compare a ranked candidate again before saving a manual plan.

The read-only route is
`GET /api/v1/profiles/managed-teams/{id}/replacement-rankings`.
It accepts the roster snapshot ID, drop ID, availability offset, optional date
bounds and repeated `priority` parameters. Each response ranks one candidate
page using observed games. Opponent matchups and future production are outside
this calculation.

## Historical measures

- Points use the league's stored weights and supported bonuses. The result
  shows each player's observed total and per-game average with the difference.
  The sample sizes and dates appear separately. A missing required game stat
  or scoring rule leaves the corresponding score and difference unavailable.
- NBA counting categories show observed contributions gained and lost. Shooting
  categories show each player's own makes/attempts rate. For roster impact,
  sum the remaining roster's makes and attempts first, then add the outgoing
  player's counts for **before** or the incoming player's counts for **after**.
  This uses the current roster, including its bench, across the historical
  window. Missing roster evidence or a zero total denominator leaves the
  respective percentage unavailable. Personal priorities come from the current
  browser's separate preferences for that team.
- Observations come from regular-season logs. Upcoming schedule dates, when
  imported, refer to the last observed professional team in the sample. They
  provide schedule context. The comparison makes no prediction about player
  participation or future results.

The read-only endpoint is
`GET /api/v1/profiles/managed-teams/{id}/add-drop-comparison`. Pass
`snapshot_id`, `add_id`, `drop_id`, and the selected `availability_offset`.
Optional `date_from` and `date_to` are ISO dates. Blocked checks return their
evidence without a score comparison. Complete any action in the fantasy
provider's app.

## Manual handoff

After a comparison, **Save manual plan** checks the same league snapshot,
availability page, and roster rules again. If the player moves to waivers,
the roster changes, or another check changes, review the refreshed comparison
before saving. A blocked move cannot be saved. The provider link always opens
the provider's fantasy site for manual review.

Saved plans show the account label, team, league and season, players,
vacated slot, eligibility, and snapshot checks. They are stored per managed
team in the current browser. A repeated save of the same plan keeps a single
entry. The history identifies plans tied to earlier roster snapshots. After
checking the fantasy app, open the plan and record a completed, pending,
rejected, or canceled outcome. The plan displays the last status you recorded
and its timestamp. Choose **No outcome recorded** and **Clear outcome** to
remove the entry. These self-reported outcomes are stored alongside the plans
in this browser and can be updated without a provider request.

The read-only history shows provider-reported activity from
[Sleeper](sleeper-transaction-history.md), [ESPN](espn-transaction-history.md),
and [Yahoo](yahoo-sync.md#read-endpoints). Issue
[#27](https://github.com/eric99r/RosterIQ/issues/27) remains open for authorized
integration writes and remaining provider history coverage. The
[provider capability review](https://github.com/eric99r/RosterIQ/pull/59)
tracks approval and documented interface requirements.
