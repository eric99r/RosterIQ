# NBA matchup planner

In **My Teams → Add/drop comparison**, open **NBA matchup planner** for an
NBA categories roster. Enter a manual scoreboard or preview the current
or a numbered Yahoo week for a connected standard nine-category team.
Applying the preview replaces the selected matchup's scoreboard, dates,
and mode and clears remaining-start estimates. The timestamp shows when
Yahoo was checked. The current scoreboard displays Yahoo's results when
provided, including a reported final win, loss, or tie.

Enter shooting makes and attempts for estimates. If Yahoo sends only a
display percentage, the planner shows that percentage on the current
scoreboard. It leaves the projection unresolved until makes and attempts
are available. Editing imported totals or dates returns the saved matchup to
manual scoring.
Set known future scoreboards to zero when the matchup has yet to start.
Separate matchups and scoring selection stay in the current browser for this
team. Select Yahoo's category or one-win format and apply the provider
tiebreaker to any tied matchup.

Enter estimated remaining production for both teams, with the outgoing
player included in the current-roster estimate. Compare this baseline with
a ranked replacement from the current provider page or a manually entered
swap. Each matchup has its own usable starts for the incoming and outgoing
players. Confirm those starts after checking position eligibility, games
already started, lineup locks, lineup openings, adding limits and waiver
timing in the fantasy app.

For a ranked pickup, **Estimate usable starts** checks the saved NBA
calendar and the starter slots available on each date. A player counts
when there is an eligible assignment without benching an otherwise usable
teammate. The estimate uses the last observed professional team for each
player. It excludes same-day games because the calendar lacks tipoff times,
and it omits games already started. For a waiver candidate, enter the first
date the player can start if the claim clears. Both the pickup and drop
counts begin on that date, so earlier starts by the outgoing player stay
in the baseline.

The estimate rechecks provider availability, lineup eligibility and known
acquisition limits. Weekly or unsupported locks, missing identities, and
calendar gaps leave the start estimate unresolved. Review the displayed
checks, then use the estimate to fill the editable counts. Confirm the
starts in the planner after checking the actual lineup and waiver rules.

The swap subtracts the outgoing player's estimated remaining production
and adds the incoming player's observed or manually entered per-game
production times usable starts. Already earned statistics stay intact.
Shooting adds and subtracts makes and attempts before dividing. Turnovers
favor the lower total. A missing or impossible input leaves a category
unresolved. The planner shows current, keep, and swap outcomes, including
whether an estimate could swing a category or put a lead at risk.

Use **Add upcoming matchup** to compare the same pickup across multiple
date windows. Remaining production estimates are entered manually. The
schedule estimates assume a flexible daily lineup, and the planner does not
verify the league's dated lineup or tipoff locks. Live Yahoo verification
remains tracked in [#68](https://github.com/eric99r/RosterIQ/issues/68).

Yahoo authorizes the saved team's scoreboard with the existing account
connection. The API requests the documented league scoreboard, verifies the
league, season, week, and selected matchup, and returns only the two teams'
category evidence. The provider's [Fantasy Sports API reference](https://sports.yahoo.com/developer/docs/)
documents the resource. The [Yahoo API Go wrapper reference](https://pkg.go.dev/github.com/n-ae/yahoo-fantasy-sports-api-go/v2/pkg/yahoo#pkg-constants)
documents the NBA shooting stat IDs.
