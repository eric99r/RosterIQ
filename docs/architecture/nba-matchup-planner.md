# NBA matchup planner

In **My Teams → Add/drop comparison**, open **NBA matchup planner** for an
NBA categories roster. Enter a manual scoreboard or preview the current
or a numbered Yahoo week for a connected standard nine-category team.
Applying the preview replaces the selected matchup's scoreboard, dates,
and mode and clears remaining-start estimates. The timestamp shows when
Yahoo was checked. The current scoreboard displays Yahoo's results when
provided, including a reported final win, loss, or tie.

For a scheduled week before its Eastern start date, choose **Add as upcoming
matchup** to save a separate plan. Reopening a week you already saved takes
you to that matchup. When Yahoo shows that the week has yet to begin and
reports no scoring, the planner starts both scores at zero.

Enter shooting makes and attempts for estimates. If Yahoo sends only a
display percentage, the planner shows that percentage on the current
scoreboard. It leaves the projection unresolved until makes and attempts
are available. Editing imported totals or dates returns the saved matchup to
manual scoring.
Set known future scoreboards to zero when the matchup has yet to start.
Separate matchups and scoring selection stay in the current browser for this
team. Select Yahoo's category or one-win format and apply the provider
tiebreaker to any tied matchup.

Enter estimated remaining production for both teams, or choose **Estimate
remaining production**. An imported Yahoo scoreboard selects the saved
opponent roster by team ID, even if its name changes. For a manual matchup,
choose the opponent from the league's saved teams. Editing scores keeps
the linked opponent. Editing the matchup dates lets you choose a roster
again. RosterIQ uses eligible lineup slots, the imported NBA calendar,
and recent regular-season production. It counts starters before bench players
when a date has limited space. A selected drop has last priority from the
first usable swap date so the baseline agrees with the lost-start estimate.

To estimate player production, use up to 30 days of available game logs
with at least three played games per included player. A missing stat for
any scheduled starter leaves that category unresolved. The preview shows
expected starts, estimated counts, and shooting makes and attempts. Applying
it fills only categories with evidence and leaves manual values for the rest.
The estimate includes today's games before the first relevant tipoff when
the saved league rules confirm per-game locks or no locks. If a relevant
game has started or its timing is unknown, review today's actual lineup
and enter any remaining production for today manually.

Compare this current-roster baseline with
a ranked replacement from the current provider page or a manually entered
swap. Each matchup has its own usable starts for the incoming and outgoing
players. Confirm those starts after checking position eligibility, games
already started, lineup locks, lineup openings, adding limits and waiver
timing in the fantasy app.

For a ranked pickup, **Estimate usable starts** checks the saved NBA
calendar and the starter slots available on each date. A player counts
when there is an eligible assignment without benching an otherwise usable
teammate. The estimate uses the last observed professional team for each
player. Enter the first usable date to include today's starts if the move
can take effect today. For a waiver candidate, enter the first date the
player can start if the claim clears. Both the pickup and drop counts begin
on that date, so earlier starts by the outgoing player stay in the baseline.

The estimate rechecks provider availability, lineup eligibility and known
acquisition limits. Weekly or unsupported locks, missing identities, and
calendar gaps leave the start estimate unresolved. Review the displayed
checks, then use the estimate to fill the editable counts. Confirm the
starts in the planner after checking the actual lineup and waiver rules.

Open **Check Yahoo lineup by date** to view your connected team's assigned
starting, bench, and injury slots for a matchup date. The preview shows
when Yahoo was checked and leaves the saved roster and planner inputs
untouched. Use the displayed assignments when reviewing your starts, then
confirm game and lock status in the fantasy app.

The swap subtracts the outgoing player's estimated remaining production
and adds the incoming player's observed or manually entered per-game
production times usable starts. Already earned statistics stay intact.
Shooting adds and subtracts makes and attempts before dividing. Turnovers
favor the lower total. A missing or impossible input leaves a category
unresolved. The planner shows current, keep, and swap outcomes, including
whether an estimate could swing a category or put a lead at risk.

Use **Add upcoming matchup** to compare the same pickup across multiple
date windows. Use **Compare with another pickup** to compare two ranked
players replacing the same drop. Model and confirm each player's usable
starts separately against the same keep-roster totals. The comparison
counts category wins as one point and ties as half a point, using only
categories with results for both pickups. It shows the current matchup
and combines upcoming estimates when the compared windows do not overlap.
Dates follow the NBA calendar in Eastern Time. After migrating
an existing database, refresh NBA data for the season to import tipoff times
and sync the Yahoo roster to refresh the league's lineup rules. The planner
uses the saved roster to estimate lineup assignments. Live verification
of Yahoo's dated lineups remains tracked in [#68](https://github.com/eric99r/RosterIQ/issues/68).

Yahoo authorizes the saved team's scoreboard with the existing account
connection. The API requests the documented league scoreboard, verifies the
league, season, week, and selected matchup, and returns only the two teams'
category evidence. The provider's [Fantasy Sports API reference](https://sports.yahoo.com/developer/docs/)
documents the resource. The [Yahoo API Go wrapper reference](https://pkg.go.dev/github.com/n-ae/yahoo-fantasy-sports-api-go/v2/pkg/yahoo#pkg-constants)
documents the NBA shooting stat IDs.
