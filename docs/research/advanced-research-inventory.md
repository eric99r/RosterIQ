# Advanced research feature and source inventory (RIQ-21 / #22)

Reviewed December 19, 2026. This decision record defines the next bounded
implementation for [#23](https://github.com/eric99r/RosterIQ/issues/23).
The three managed fantasy teams use Yahoo NBA, ESPN NFL and Sleeper NFL.
Research should work before league setup, so the MVP 2 metric set uses public
historical observations. League-specific fit and scoring configuration belong
to MVP 3, and roster transactions belong to MVP 4.

## Platform offerings

| Platform | Public/free offering | Paid offering and access evidence | RosterIQ opportunity |
| --- | --- | --- | --- |
| Yahoo NBA | Free season-long public/private leagues. The supplied desktop screenshot shows category counts, attempts, recent periods, rankings, roster/start percentages and comparison navigation. Availability of every individual tab on a free account was not independently tested. | Yahoo Help explicitly places Advanced Stats behind Plus. Research Assistant, trade insights and lineup assistance are listed as Plus benefits. Yahoo also markets an annual Ultra tier. Exact checkout price was unavailable in the reviewed public pages. [Y1–Y4] | Weighted shooting efficiency, role/production comparisons, splits and variability from public box scores. |
| ESPN NFL | Sortable stats, live box scores, news, public player rater definitions, opponent-rank and ownership/start indicators. The 2025 announcement made all ESPN fantasy football articles accessible, and the 2026 release describes ongoing analyst content. [E1–E3] | ESPN+ media kit describes subscriber analysis/tools, but the sport-specific 2025 announcement supersedes older fantasy-article paywall claims. ESPN Select costs $13.99/month or $139.99/year as of the Nov 9, 2026 support update. Current access to each specific premium fantasy tool is unverified. [E3–E5] | Role and efficiency evidence, historical consistency, opponent/date splits, and D/ST matchup context from public stats. |
| Sleeper NFL | Its 2026 product page markets free season-long leagues and research with news and roster/start percentages. The official read-only API documents player/league records and market add/drop counts. [S1–S2] | No paid research tier is established by the reviewed sources. Separate paid games or external products are outside scope. | Optional public market activity as a distinct later signal, and current NFL historical research from nflverse. |

Access to an app feature does not establish a licensed endpoint for its data.
The Yahoo developer API documents sports resources through OAuth, but Plus/Ultra
analytics availability through that API was not established. ESPN's public
player rater is a human-facing glossary and research surface, and a supported
premium analytics API was not identified. Sleeper's documented add/drop endpoint
returns a bounded list of player IDs and event counts. Its roster/start percentages
are advertised in the app, with no verified public history or denominator API for
those percentages. [Y5, E2, S2]

## Source contracts and observation evidence

| Code | Inputs and history | Cost and use boundary |
| --- | --- | --- |
| B | SportsDataverse/hoopR ESPN NBA player box scores, player/game IDs, explicit played/starting flags, dates, counts and shooting attempts. RosterIQ seasons start in 2023 and span four supported start years through 2026. | Public CSV, no account/key; attribution to SportsDataverse/hoopR and upstream ESPN with transformation and license notes. Existing local learning use; review upstream terms before redistributing data commercially. [B1–B3] |
| BS | NBA schedule feed, game ID/date/teams and explicit game status, same four seasons as B. | Public CSV, same attribution/access boundary as B. [B2] |
| F | nflverse weekly player stats and nfldata schedules, exact GSIS/game IDs, team/opponent, phase/week, attempts, carries, targets and outcomes. Project floor 2023 through configured NFL season. | Public CSV, nflverse data repository CC BY 4.0; attribute nflverse and nfldata/Lee Sharpe and identify transformations. [F1–F3] |
| FT | nflverse team weekly stats, keyed by game ID and team. Includes attempts, carries, targets and D/ST event counts. Existing D/ST import covers 2023–26; team offensive denominators are verified below but require persistence through #11. | Public CSV, same nflverse attribution and correction schedule as F. [F1–F3] |
| FS | nflverse/PFR snap counts and separate player ID crosswalk; PBP and participation have different contracts and publication schedules. | Public releases, PFR attribution and field-specific terms require review; FTN participation has CC BY-SA 4.0 conditions and arrives after the postseason from 2023 onward. [F2, F4–F5] |
| SM | Sleeper documented market add/drop feed; returned counts within requested recent lookback (24 hours by default). No historical roster percentage time series is verified. | Free documented non-commercial API access with attribution and reasonable request limits; commercial licensing requires contact. [S2] |

### Live verification

Public NFL team/player CSVs were downloaded from the `stats_team` and
`stats_player` releases on December 19 without credentials. The probe joined
nonempty player IDs for QB/RB/WR/TE on exact (game ID, team) pairs and checked
that each of attempts, carries and targets was present and no player count
exceeded its corresponding team count.

| Season | Unique team-game rows | Eligible player-game rows | Missing joins / missing inputs / numerator above denominator |
| --- | ---: | ---: | --- |
| 2023 | 570 | 6,080 | 0 / 0 / 0 |
| 2024 | 570 | 6,153 | 0 / 0 / 0 |
| 2025 | 570 | 6,325 | 0 / 0 / 0 |
| 2026 | 418 | 4,692 | 0 / 0 / 0 |

All team rows contained the three denominator fields. The 2026 file is
in-season and incomplete by calendar design. These counts describe the observed
release, with later corrections or new games expected. Zero team attempts or
targets still require a null rate. Import validation must repeat the identity,
coverage and consistency checks on every refresh.

The local NBA played-log audit used existing imported snapshots, not a new
download. Selected shooting inputs, points, assists, rebounds and turnovers
were populated in all checked played rows. The audit also inspected schedule
status counts and explicit starter flags.

| NBA start year | Played rows checked | Missing minutes | Unknown starter flag | Imported schedule status counts |
| --- | ---: | ---: | ---: | --- |
| 2023 | 28,270 | 0 | 0 | 1,314 final, 2 postponed |
| 2024 | 28,263 | 83 | 0 | 1,318 final, 5 postponed |
| 2025 | 28,652 | 23 | 0 | 1,320 final, 4 postponed |
| 2026 | 6,891 | 4 | 0 | 311 final, 918 scheduled |

Historical NBA snapshots remain as imported. The current-season count reflects
the existing successful import time and should not be presented as the latest
available December 19 box scores. The NFL local D/ST counts match the team-row
counts above. Schedule dates and actual stat observations have separate meanings.

The documented Sleeper market endpoints returned five records each for adds and
drops using a 24-hour lookback and limit of five. Each sampled record contained
a string player ID and an integer count. This verifies the bounded free API
contract on the review date, with historical ownership percentages still unavailable.

## Decision matrix for #23

Definitions use sums over the selected sport, season, phase and inclusive date
range, so rate calculations weight their actual opportunities. Every rate returns
its numerator, denominator, supporting game count, coverage and source/snapshot
time. If a required input is missing for a selected game, the affected aggregate
is unavailable. Zero denominators are unavailable. Real zero observations count.
NBA uses explicitly played games. NFL uses recorded games and does not infer
participation from missing rows. No comparisons mix positions or leagues to assign
value. Source codes refer to the history, access cost and use boundaries above.

| Priority | Candidate | Value when evaluating a pickup | Definition / required inputs | Source and implementation gate |
| --- | --- | --- | --- | --- |
| A | NBA effective FG% (eFG%) | Distinguish shooting results when three-point volume changes | 100 × (sum FGM + 0.5 × sum 3PM) / sum FGA | B; existing fields |
| A | NBA true shooting % (TS%) | Scoring efficiency across shots and free throws | 100 × sum PTS / (2 × (sum FGA + 0.44 × sum FTA)); conventional estimate [B3] | B; existing fields |
| A | NBA points per 36 minutes | Compare scoring productivity at different playing time | 36 × sum PTS / sum minutes | B; minutes missing for some played records |
| A | NBA assist/turnover ratio | Ball-handling efficiency | sum AST / sum TO | B; existing fields |
| A | NBA start rate | Evidence of changing rotation role | 100 × explicit starts / selected played games, requiring all selected starter flags | B; explicit flags |
| A | NFL yards per attempt / carry / target / reception | Separate efficiency from opportunities | Passing yards / attempts, rushing yards / carries, receiving yards / targets, receiving yards / receptions; each is ratio of sums | F; existing fields |
| A | NFL opportunities per game (RB/WR/TE) | Detect increasing workload | Sum carries + targets divided by selected recorded games; label as opportunities, since targets can miss | F; existing fields |
| A after #11 | NFL target share, carry share, pass-attempt share | Find a larger fraction of a team's opportunities | 100 × sum corresponding player count / sum corresponding team count over exact player-game/team matches | FT + F; persist team denominators with scoped refresh and validate join/version. Different team matches allowed on different dates. |
| A | NBA/NFL/D/ST consistency | Distinguish steady contribution from volatile spikes | Population standard deviation of selected per-game values, requiring all values and at least 3 records; NBA PTS/minutes, NFL source PPR, D/ST sacks/interceptions | B/F/FT; existing fields |
| A | Home/away and opponent splits | Evaluate historical production in specific contexts | Group recorded games by verified schedule home/away side and exact opponent code, then calculate the same totals/rates/averages and sample counts for each bucket | B+BS/F/FT; unmatched schedule -> unknown bucket |
| A | NBA upcoming fixture counts (7 and 14 calendar days), NFL next fixture | Streaming and bye/matchup context | Count explicit upcoming NBA scheduled games within [as-of date, as-of date + days); next NFL scheduled fixture = earliest recorded fixture on/after date | BS/F; last observed team or verified D/ST franchise, exclude cancelled/postponed, label team basis, unknown schedule coverage -> unavailable; no inference of playable fantasy starts |
| Existing | D/ST sacks, INT, defensive and ST TD, blocks, scoreboard points against | Whole-unit historical production | Per-game/total imported team counts; historical sack and interception change already available | FT; existing #37/#41, include in splits/consistency |
| Existing | Historical trend windows and comparisons | Side-by-side evidence of recent change | Disjoint game windows, existing rule version and sample thresholds; shared date-period comparison | B/F/FT; already implemented |
| Later | NFL snap share, air-yards share, scoring-area carries/targets | Role and scoring opportunity | Snap count / offensive team snaps; air yards / team air yards; count qualifying red-zone events from dated play evidence | FS/FT/F; validate crosswalk, event boundaries and missing coverage in a separate task. Fields are not yet persisted. |
| Later | NBA usage, touches, potential assists, rebound chances, on/off, plus-minus, win shares | Context on role and impact | Usage requires team/on-court possession context; tracking requires dedicated event inputs; on/off requires lineup state; win shares require a full specified model | No validated source contract for these metrics in current adapter. Yahoo's paid tools are not a data license. [Y2,B3] |
| Later | NFL routes and targets per route | Receiving opportunity | Targets / verified routes run | FS; 2023+ participation availability is delayed until after postseason, and route eligibility definition requires verification. No current-season promise. |
| Later | Market movement and ownership | Understand community interest | SM's add/drop counts per requested lookback, separate from league availability and percentages | SM; documented free non-commercial feed, requires scoped import/freshness and ID matching. Ownership/start % history unverified. |
| Later | Fantasy-specific D/ST points/yards allowed, opponent rank | Contextual matchup research | Play attribution for points/yardage allowed and supported scoring definitions; historical position production relative to league-defined comparison pool | FT/F/FS; scoreboard points and all-unit recoveries cannot stand in for fantasy scoring. ESPN's opponent rank is platform-specific. |
| MVP 3/4 | Roster fit, availability, personalized ranks, trade/lineup recommendations | Decisions specific to the user's roster | Imported league scoring, eligibility, full-roster availability, waivers and lineup constraints; authorized transactions in MVP 4 | Platform OAuth/read-only adapters and league rules. No account or subscription needed for priority A features. |
| Deferred | Projections, proprietary rankings, matchup probabilities | Forecast future production | Model inputs, point-in-time evaluation and explicit scoring rules | No verified accessible/licensed proprietary model. Outside historical analytics MVP. |

### Bounded scope and delivery sequence

1. Complete #10 verification of box-score/schedule status and replay coverage.
2. Complete #11 by importing and retaining FT attempts/carries/targets on
   (season, phase, game ID, team), alongside existing athlete observations and
   D/ST metrics. Source counters and source versions must survive correction
   imports; no summing only rostered or position-filtered player denominators.
   Explicit unavailability remains for individual byes/DNP and routes where
   no authoritative evidence is supplied.
3. Implement priority A in #23. Provide a versioned calculation module using
   testable arithmetic and the shared historical windows. Surface metrics in
   the existing player research/compare views with position-appropriate columns,
   splits and sample support. Extend trend evidence for share changes in percentage
   points when the denominator contract exists; keep existing trend metrics
   and thresholds available. Add schedule summary context and D/ST consistency.
   NFL fixture status remains unknown where the source supplies no explicit
   status; label the next fixture as recorded schedule context with that caveat.

Numeric examples to use for #23 verification: FGM 10, 3PM 4, FGA 20 yields eFG% 60;
PTS 26, FGA 20, FTA 4 yields TS% approximately 59.74; 18 points in 24 minutes
yields 27 points per 36. For two games with player targets 4 and 8 against
team targets 20 and 40, target share is 20%. With player targets 4 and 8 against
team targets 10 and 40, the weighted share is 24%, not the unweighted average
of game shares (30%). Missing denominator and zero attempts require explicit
null outputs. Population standard deviation of [0, 3, 6] is approximately 2.45.
Include actual zero, missing input, short sample, overlapping date boundary,
trade/team change, phase mismatch, schedule mismatch, and corrected-stat tests.
Check that the UI distinguishes totals, per-game averages and rates, with mobile
table scrolling and source timestamps.

## Sources

Access reviewed December 19, 2026. Public documentation/marketing describes
offered functionality; it does not establish authenticated access to private
league data. Prices reflect the dates indicated above.

- Y1 [Yahoo Fantasy Plus FAQ](https://help.yahoo.com/kb/fantasy-basketball/yahoo-fantasy-faq-sln35634.html)
- Y2 [Yahoo NBA advanced stats help](https://help.yahoo.com/kb/fantasy-basketball/overview-advanced-stats-tknproductsportsfantasyname-basketball-sln36389.html)
- Y3 [Yahoo Plus and Ultra offerings](https://fantasysports.yahoo.com/lp/plus)
- Y4 [Yahoo basketball game overview](https://help.yahoo.com/kb/fantasy-basketball/check-fantasy-basketball-overview-sln6813.html)
- Y5 [Yahoo developer API overview](https://developer.yahoo.com/api/)
- E1 [ESPN Fantasy Football support, updated March 10, 2026](https://support.espn.com/hc/en-us/articles/115003857552-ESPN-Fantasy-Football)
- E2 [ESPN public player rater and glossary](https://fantasy.espn.com/football/playerrater)
- E3 [ESPN 2025 fantasy announcement](https://espnpressroom.com/press-release/espn-fantasy-football-30th-anniversary-new-design-new-features-all-new-fantasy-app-for-2025/) and [August 3, 2026 announcement](https://espnpressroom.com/press-release/espn-fantasy-football-celebrates-being-named-official-fantasy-game-of-the-nfl-with-new-features-games-campaigns-and-more/)
- E4 [ESPN+ subscriber media kit](https://us.espnpressroom.com/espnplus/)
- E5 [ESPN plan prices, updated November 9, 2026](https://support.espn.com/hc/en-us/articles/40375475974036-ESPN-Select-or-Unlimited-Plans-and-Prices)
- S1 [Sleeper 2026 fantasy football product page](https://sleeper.com/fantasy-football)
- S2 [Sleeper official API](https://docs.sleeper.com/#trending-players)
- B1 [hoopR NBA source documentation](https://github.com/sportsdataverse/hoopR-nba-data)
- B2 [NBA ingestion and attribution decision](../architecture/nba-research.md) and [schedule releases](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_nba_schedules)
- B3 [NBA statistical glossary](https://www.nba.com/stats/help/glossary)
- F1 [nflverse data and license](https://github.com/nflverse/nflverse-data/blob/main/LICENSE.md), [player release](https://github.com/nflverse/nflverse-data/releases/tag/stats_player), [team release](https://github.com/nflverse/nflverse-data/releases/tag/stats_team), [nfldata schedules](https://github.com/nflverse/nfldata)
- F2 [nflverse data update schedule](https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html)
- F3 [Team stat loader](https://nflreadr.nflverse.com/reference/load_team_stats.html) and [player/team aggregation implementation](https://github.com/nflverse/nflfastR/blob/master/R/calculate_stats.R)
- F4 [Snap counts](https://nflreadr.nflverse.com/reference/load_snap_counts.html)
- F5 [Participation data and license](https://nflreadr.nflverse.com/reference/load_participation.html)
