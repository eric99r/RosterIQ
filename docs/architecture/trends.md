# Explainable trends — RIQ-13

`GET /api/v1/trends?sport=NBA` (or `NFL`) compares non-overlapping historical
observations. It reads the existing logs; no migration, refresh job, Redis or queue
is introduced. The RIQ-14 UI is at `http://localhost:3000/#trends`; the sidebar and
both sport research pages link to it. The sport-specific entry URLs are
`/#trends-nba` and `/#trends-nfl`. Explore the API in `http://localhost:8000/docs`.

## Windows and samples

NBA defaults to the last 5 explicitly played records versus the preceding 10;
NFL defaults to the last 3 recorded game logs versus the preceding 3. Request
`recent_games`, `baseline_games`, `min_recent` and `min_baseline` to customize them.
Minimums default to the requested window sizes. A minimum larger than its window
is rejected. Limits are 20 recent and 40 baseline games.

Windows are per player, within one season and REG/POST phase. An inclusive
`as_of=YYYY-MM-DD` filters game dates before selecting windows (default: current
UTC date). NBA DNP/unknown-participation rows are excluded from both windows and
counted in the response. NFL missing weeks are not manufactured as zero, byes or
DNPs. Actual date ranges and source game IDs make membership inspectable.

The baseline starts after the entire requested recent window, never inside it.
Lowering a minimum can permit a shorter baseline; it does not shift boundaries to
reuse recent games. Short samples or any missing selected metric produce
`insufficient_evidence` for that dimension. Observed deltas may still be returned
with short-sample reasons; they do not grant a rising/falling classification.

`as_of` queries use today's corrected database. They are **not** an archive of
what was known on that historical date and must not be used as leakage-free
backtest evidence. RIQ-16 needs point-in-time source snapshots for that purpose.

## Rule version: observed-opportunity-v1

| Sport/position | Opportunity proxy (`role`) | Production |
| --- | --- | --- |
| NBA | Minutes per played record | Points per played record |
| NFL QB | Pass attempts per recorded game | Source PPR per recorded game |
| NFL RB | Carries + targets per recorded game | Source PPR per recorded game |
| NFL WR/TE | Targets per recorded game | Source PPR per recorded game |
| Other NFL positions | Insufficient opportunity evidence | Source PPR when available |

These are narrow proxies, not a complete model of role or fantasy value. For
example, NBA points omit other fantasy categories and QB attempts omit rushing
opportunity. RB carries and targets are summed as counts without assigning them
equal fantasy value. Each dimension reports its fields and coverage. NFL position
changes within the compared observations suppress the role label.

Absolute delta = recent average minus baseline average. Relative delta = absolute
delta divided by a strictly positive baseline, multiplied by 100; otherwise null
with a reason. Negative PPR baselines never create misleading growth percentages.

Classify rising/falling when the absolute change reaches the larger of 10% of the
absolute baseline or the floor below. Otherwise classify steady. Boundaries are
inclusive. Minimum sample/coverage rules take precedence.

| Dimension | Absolute floor |
| --- | --- |
| NBA minutes | 2 minutes |
| NFL opportunity | 1 attempt/carry-or-target |
| NBA points / NFL PPR | 2 points |

These transparent starting thresholds are heuristics, not validated predictors or
calibrated confidence. The response exposes the version and effective threshold.
Production and opportunity labels remain separate: hot scoring with unchanged
minutes returns production rising / role steady. Do not infer an injury cause.

NBA shooting rates use summed makes / summed attempts, with changes in percentage
points. Zero attempts or missing values yield null. NFL team denominators and
historical shares are available through the NFL research endpoints. RIQ-23 adds
weighted target, carry and pass-attempt share changes in percentage points over
the same disjoint windows. Both windows must meet the configured minimum and
have complete matching team counts; position changes withhold the delta. Routes
and dated injury explanations are also unavailable; no labels invent that evidence.

## API and traceability

Filters: `sport`, `season`, `season_type`, `as_of`, literal name `q`, latest eligible
`position`, `role_label`, `production_label`. Labels are `rising`, `falling`,
`steady`, `insufficient_evidence`. NFL supports imported seasons from 2023; NBA
uses the existing season-start-based three-year cutoff.

Sort by `name`, `role_delta`, or `production_delta`; `direction=asc|desc`.
Null deltas sort last in either direction; ties use name and provider ID.
Filter NFL positions before comparing role deltas across unlike opportunity units.
`limit` (1–100) and `offset` paginate after classification/filtering/sorting.

Responses include provider-scoped IDs, rule version, calculation timestamp,
source freshness/last success/latest attempt, actual windows, samples, metric
coverage, deltas and reasons. Unknown source freshness is preserved, not replaced
with the calculation time. A source correction changes derived trends immediately.

```text
/api/v1/trends?sport=NBA&role_label=rising&sort=role_delta&direction=desc
/api/v1/trends?sport=NFL&position=WR&recent_games=3&baseline_games=3
/api/v1/trends?sport=NBA&as_of=2026-11-30&min_baseline=5
```

## Design and verification

The frozen `Policy` and `Observation` dataclasses serve the same purpose as Java
records. Pure calculation functions receive values and produce evidence; they
have no database or HTTP dependencies. SQLAlchemy services adapt sport-specific
logs into observations; FastAPI validates request parameters. This separation
allows hand-calculated fixtures to test rules without external providers.

Computing on read avoids stale materialized summaries after corrections. An SQL
window-function implementation or materialized cache is an alternative if measured
load requires it. Current reads remain bounded to one imported sport/season.

`tests/fixtures/trends.json` covers steady minutes/hot scoring, rising minutes/flat
scoring, declining opportunity, missing metrics and zero baseline. Tests also
verify weighted shooting, negative baselines, DNP/unknown participation, sample
minimums, position changes, inclusive as-of boundaries, corrections, filters and
pagination. Run focused tests in the existing Linux checks image during edits,
then the full backend pipeline once before delivery. No live provider calls are
needed for trend calculations or tests.

## Research UI — RIQ-14

The standalone page requires no fantasy profile. Choose a sport, season, phase,
position and comparison preset (3/3, 3/5 or 5/10). Direction filters apply to the
selected opportunity/production dimension, while every card still shows both.
Sorting and pagination use the backend's calculated results. Changing sport resets
incompatible positions and restores its default window; other filters reset paging.

Cards show recent/baseline averages, absolute changes, sample counts, and readable
threshold or missing-evidence reasons. Missing averages display an em dash; zero
is preserved. Source age, latest import outcome and last successful refresh stay
separate. A failed refresh never masquerades as a fresh success.

The native dialog supports Escape, focus containment and return to the invoking
button. It fetches the player's season logs, then matches only the game IDs in the
returned recent/baseline windows. It never constructs comparison windows in the
browser. Removed/unavailable source games display missing rows. Source corrections
between the two reads can change the log values; the dialog explains that trends
should be reloaded after source refresh. Immutable point-in-time snapshots remain
future work.

This view uses existing log APIs; #20 remains open for its broader opponent/status
filters, game-log pagination and schedule coverage. No backend or database changes
are required for RIQ-14. React tests cover query filters, paging reset, null/zero,
disjoint log membership, insufficient history, errors/retry and focus restoration.
Chromium checks standalone and research-page navigation, desktop/mobile layout and
real imported evidence. No provider network calls are made by these tests.
