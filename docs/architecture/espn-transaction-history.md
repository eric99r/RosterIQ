# ESPN NFL transaction history

From **My Teams**, select a signed-in ESPN team and load a week from 1 through
18. The backend rechecks the saved team's owner against ESPN before reading
the league feed. Each page is scoped to the saved league, season, team, and
the transaction's recorded scoring period. The response uses `Cache-Control:
no-store` and reports when the feed was fetched.

The feed can return transactions from neighboring weeks in the same request,
including rows with scoring period zero. RosterIQ uses only rows tagged with
the selected week and keeps events initiated by the selected team or moves
involving that team. The table can show players added or dropped, lineup slot
changes, and recorded outcomes. Waiver bids are shown when the league uses
an acquisition budget and the selected team initiated the claim. Player names
come from ESPN-scoped catalog mappings, with provider IDs as a fallback.

An empty result means ESPN supplied no matching events for that week. Feed
coverage can vary by league and season. A trade proposal or acceptance
describes that event, and an executed event does not establish that the
underlying trade settled. The history makes read-only requests and does not
turn saved RosterIQ plans into provider transactions.

The endpoint is based on a community-documented ESPN interface. Field and
event references are available in
[league requests](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/league.py),
[transaction parsing](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/transaction.py),
and [event constants](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/constant.py).
