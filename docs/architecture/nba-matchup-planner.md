# NBA matchup planner

In **My Teams → Add/drop comparison**, open **NBA matchup planner** for an
NBA categories roster. This version uses manual scoreboard and matchup
dates for the standard nine categories. Enter shooting makes and attempts.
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

The swap subtracts the outgoing player's estimated remaining production
and adds the incoming player's observed or manually entered per-game
production times usable starts. Already earned statistics stay intact.
Shooting adds and subtracts makes and attempts before dividing. Turnovers
favor the lower total. A missing or impossible input leaves a category
unresolved. The planner shows current, keep, and swap outcomes, including
whether an estimate could swing a category or put a lead at risk.

Use **Add upcoming matchup** to compare the same pickup across multiple
date windows. This manual workflow uses user-entered baselines and usable
starts. Automatic Yahoo scoreboard, schedule and lock integration are
tracked in [#68](https://github.com/eric99r/RosterIQ/issues/68).
