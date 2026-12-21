# Advanced historical research (issue #23)

The research inventory approved the bounded metric set in
[advanced research inventory](../research/advanced-research-inventory.md).
The NBA and NFL research pages have a Statistics selector for Box score and
Advanced. D/ST uses team consistency metrics in the same NFL research table.
Select a column to sort, a player to see definitions and exact game evidence,
or the home/away and opponent splits to inspect a particular metric.

## Calculation contract

`app.core.advanced_metrics` implements `historical-advanced-v1`. It receives
the observations already selected by the historical window. NBA records must
be explicitly played; NFL and D/ST use recorded games. The same calculator
serves research summaries, game logs, discovery summaries and comparisons.
No new data import or schema migration is necessary.

| Metric | Definition over selected games |
| --- | --- |
| NBA eFG% | 100 × (sum FGM + 0.5 × sum 3PM) / sum FGA |
| NBA TS% | 100 × sum PTS / (2 × (sum FGA + 0.44 × sum FTA)); conventional estimate |
| NBA PTS/36 | 36 × sum PTS / sum minutes |
| NBA AST/TO | sum AST / sum TO |
| NBA Start % | 100 × explicit starts / selected played games |
| NFL Pass Y/A | sum passing yards / sum attempts |
| NFL Rush Y/C | sum rushing yards / sum carries |
| NFL Rec Y/T, Y/R | sum receiving yards / sum targets or receptions |
| NFL Opp/G | sum carries plus targets / recorded games for RB, WR and TE |
| NBA PTS/MIN SD, NFL PPR SD, D/ST sacks/INT SD | Population standard deviation of per-game values, minimum three complete observations |

Each entry in `advanced_metrics` includes value, numerator, denominator, unit,
definition, valid/expected sample counts, minimum sample count and reason when
unavailable. Ratios use combined opportunities, including real zero values.
Missing inputs, zero denominators and insufficient samples yield null. The
response carries the source, last successful import and historical period.
NFL opportunity shares use the exact game/team denominator from migration 0009.
Trend changes use percentage points and the configured recent/baseline minimums.

## Splits and schedule

Game-log endpoints expose `splits.venue` (home, away, unknown) and
`splits.opponent`. Each bucket contains its observations' game IDs, counts,
totals, averages, rates and advanced metrics, including NFL shares. The same
filters and date window apply before grouping. A missing or unmatched schedule
is grouped as unknown. The expandable splits table allows selecting any metric.

`schedule.upcoming` uses the selected season/phase and last observed team (or
verified D/ST franchise), starting at the UTC as-of date. NBA counts explicit
scheduled fixtures in half-open 7- and 14-calendar-day windows. Postponed and
cancelled games are excluded; unavailable schedule data or unknown status in a
window yields null. NFL shows the earliest recorded fixture on or after the
date, with its source status. These are recorded schedule observations and
do not verify lineup eligibility. Schedule and player provenance remain visible.

## Scope and verification

Current-season routes, tracking, snaps, air-yards/red-zone shares, usage,
ownership, personalized scoring and projections require additional inputs.
The response identifies unsupported metric groups. Tests cover weighted rates,
missing and zero inputs, source corrections, standard deviations, minimum
samples, exact matchup splits, schedule boundaries and disjoint share windows.
See `docs/TESTING.md` for the Linux test workflow.
