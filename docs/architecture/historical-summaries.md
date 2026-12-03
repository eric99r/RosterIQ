# Historical summaries — RIQ-12

The NFL and NBA research endpoints now calculate season totals, averages and
last-3/last-5 windows directly from stored game logs. No new precomputed summary
table is needed: correcting a game immediately corrects every derived window.
This favors simple, inspectable Python arithmetic for the current small dataset;
SQL/materialized aggregation is an alternative if measured workloads grow.

Inclusive date bounds are applied before each player's recent-game limit. Windows
stay inside the selected season and phase. Each response supplies actual date
bounds, sample count, requested sample size, short-sample flag, metric coverage,
and unrounded totals/averages. Pagination follows aggregation and sorting, so it
does not change the denominator. Ties sort deterministically by name and ID.

Missing is not zero. If a selected metric has missing observations, its total and
average are null and coverage explains the missing count. Real zero performances
remain part of the sample. Ratios divide summed numerators by summed denominators;
averaging game percentages would incorrectly give a 1/1 game the same influence
as a 0/9 game. The correct combined percentage is 10%, not 50%.

NFL labels averages **per recorded game** because the weekly source cannot prove
every appearance. Bye/DNP status is not inferred from absent weeks. NBA uses only
records explicitly flagged played, retaining explicit DNP/unknown observations in
the season log view. Neither denominator claims complete participation coverage.

The immutable `Window` value object is comparable to a Java record; pure
aggregation functions do not perform SQL or network I/O. FastAPI dependencies
validate request ranges, SQLAlchemy services select records, and React renders
the returned semantics. Tests use hand-calculated examples including 130/5 NFL
PPR and 1/10 shooting, not copies of the aggregation algorithm.

NFL tests: `backend/tests/test_nfl_history.py`, with the five-game fixture in
`backend/tests/fixtures/nfl_history.json`. NBA tests: `backend/tests/test_nba.py`.
Personal league scoring, projections and trend rankings remain separate work.
