# Trend evaluation protocol

RIQ-16 evaluates whether a descriptive trend label persists in later games.
Version `future-opportunity-v1` is defined before collecting later outcomes.
The declared holdout boundary is December 25, 2026. The first local archives
were captured on December 26 UTC. Historical `as_of` queries read corrected
data. Use a decision archive captured at the time for each holdout.

## Design

| Cohort | Decision windows | Outcome window |
| --- | --- | --- |
| NBA players | 5 recent played games and 10 preceding played games | First 3 played games in the next 14 UTC dates |
| NFL players | 3 recent recorded games and 3 preceding recorded games | First 2 recorded games in the next 28 UTC dates |
| NFL team D/ST | Same NFL windows, evaluated as a separate cohort | First 2 recorded team games in the next 28 UTC dates |

All samples use regular-season observations in the same season. The entire
decision date is excluded from both windows as a buffer for game-day timing.
Only the saved decision archive supplies signals and the recent baseline for
the outcome. A later correction to a game already in the decision archive
cannot become a new outcome. The outcome archive must be captured after the
entire outcome window. Evaluate each decision date independently and keep
repeat evaluations in the same cohort separate when intervals overlap.

The outcome compares average NBA minutes or NFL position-specific opportunity
in the future window against the recent average at the decision. For D/ST the
outcome is sacks per recorded game. The absolute floor is 2 minutes in NBA or
1 opportunity event in NFL, or 10 percent of the recent average if larger.
Comparisons on the inclusive boundaries qualify as rising or falling. Missing
stats, too few future observations, and NFL position-group changes are
excluded with counts. DNP and absent logs do not count as zero.

The report compares four methods on the same eligible assets.

- The current opportunity trend rule.
- The last game's opportunity compared with the rest of the recent window.
- The current production trend label, based on NBA points, NFL source PPR,
  or D/ST interceptions.
- A steady baseline for every decision.

Reports include decision and assessed counts, reasons for exclusions,
directional confusion matrices, and false positives overall and by decision
position. Accuracy is withheld for groups under 30 assessed samples. The
threshold is a reporting floor, and overlapping players and dates may be
correlated. The results support descriptive validation. Availability, season
impact, and individual forecasts are outside this evaluation. Private roster
data never enters an archive.

## Run locally

Create an ignored archive directory and capture a decision cohort on the
current date. The command reads public tables in a PostgreSQL repeatable-read
transaction. Capture timestamps come from the database clock. Each output
requires a new path.

```powershell
New-Item -ItemType Directory -Force .local/trend-evaluation | Out-Null
docker compose run --rm --no-deps -v "${PWD}/.local/trend-evaluation:/data" api python -m app.trends.evaluation capture --sport NBA --season 2026 --output /data/nba-2026-12-26.json
```

Repeat for `--sport NFL`, or add `--defense` for a separate NFL team D/ST
archive. Use a rebuilt API image with the evaluator installed. If using a
Linux shell, use `$(pwd)` for the host directory.

After collecting the full outcome window, refresh public statistics and
capture the same sport, season and cohort in a new file. For the NBA example,
the earliest outcome capture date is January 10, 2027. The initial NFL and
D/ST cohorts can be evaluated with an outcome capture on January 24, 2027 or later.

```powershell
docker compose run --rm --no-deps -v "${PWD}/.local/trend-evaluation:/data" api python -m app.trends.evaluation evaluate --decision /data/nba-2026-12-26.json --outcomes /data/nba-2027-01-10.json --holdout-from 2026-12-25 --output /data/nba-holdout-2026-12-26.json
```

The report records the input SHA-256 digests, source and import timestamps,
rule version, evaluation version and the declared holdout boundary. Retain
both input archives with the report. Synthetic tests exercise the protocol,
including future leakage and a false positive. A real result requires a later
archive spanning the entire window.
