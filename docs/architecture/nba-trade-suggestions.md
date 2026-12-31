# NBA trade suggestions

In **My Teams → NBA trade suggestions**, load the other teams in the saved
league, then choose a partner. A fresh league-wide snapshot supplies roster
ownership, eligibility, slot capacity, and pinned category rules. Each team
entry shows roster identity coverage. Empty or unresolved rosters remain
visible. Pair analysis evaluates active and bench players with verified,
unambiguous ownership.

Use the saved personal category priorities for your side, or all league
categories when none are selected. For a partner, the planner targets
categories below the median of at least three other measured rosters.
The league's preferred direction applies, including lower turnovers.
If the planner finds no below-median set, it compares the partner against
all configured categories. These are estimates of roster needs.

The calculation uses the latest 30 calendar days of available regular-season
games ending on or before the snapshot date. Each contributing player needs
at least three played games. A category uses at least 75% of each active and
bench roster, including observations for both traded players. Each value
shows the number of contributors. Counting categories compare the mean of
each player's per-game production across the roster. Shooting percentages
pool each player's per-game makes and attempts before dividing.

For each pair, check whether both resulting rosters fit their saved slots,
including reassignment options. A suggestion must improve more priority
categories than it worsens on **each** side with complete priority evidence.
The first 12 suggestions favor the smaller of the two gains in priority
categories, then the combined gain. Each candidate shows both rosters'
before/after numbers and required lineup moves. The panel counts pairs that
fail slot checks, lack evidence, or lack a net benefit for both teams.

The read-only API is
`GET /api/v1/profiles/managed-teams/{id}/trade-suggestions`.
Pass `snapshot_id` to list partners, then add `partner_id` and optional
repeated `priority` parameters to evaluate pairs. The panel opens the
provider for manual review and leaves league deadlines, trade approval,
and actual submission to the fantasy app.
