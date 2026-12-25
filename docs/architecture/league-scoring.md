# Historical league scoring

Each roster snapshot references an immutable league settings version. The
calculator uses that version and the league's sport and season to score an
asset's imported game logs. A later rule change creates a new settings version.
Stat corrections update the next calculation even when it uses an older
snapshot. This keeps the rule evidence attached to the result and avoids storing
duplicate totals every time a source corrects a box score.

## API and coverage

```http
GET /api/v1/profiles/managed-teams/{managed_team_id}/historical-scoring?asset_id={canonical_asset_id}
```

- Omit `snapshot_id` to use the current snapshot. Pass a snapshot ID from the
  selected managed team to replay its settings.
- Use inclusive ISO dates in `date_from` and `date_to`. The API accepts
  `season_type=REG` (default) or `season_type=POST`.
- The asset needs a verified, unambiguous game-log identity in the same sport.
  My Teams offers assets matched to the displayed roster. The API also accepts
  matched assets outside that roster for player research.
- Results use observed games in the league season and date window. NFL games
  need final scores. NBA games need explicit played status. The response
  includes the count of NBA logs excluded for DNP or unknown participation.
- `available` indicates full rule and stat evidence for the observed games.
  `incomplete` indicates a configuration or evidence gap. `unavailable`
  indicates no verified identity or eligible games. Counts describe the
  imported logs used by the calculation.

## Points leagues

The calculator applies stored weights to supported box-score fields and shows
each rule's per-game contribution. For example, 80 receiving yards at 0.1
points per yard and five receptions produce 8 points with a 0 reception
weight, 10.5 in half-PPR, and 13 in PPR. An observed zero is valid. A missing
stat blocks that game's score. A missing weight, unsupported active rule, or
unsupported modifier limits the result to supported contributions. The total
and average require a complete score for every observed game.

Manual imports can use raw box-score keys such as `receiving_yards`, or a
`stat_threshold_bonus` modifier. Both bonus bounds are inclusive and the
maximum is optional. The following example awards three points once per game
for 100–199 receiving yards.

```json
{
  "rule": "stat_threshold_bonus",
  "parameters": { "stat": "receiving_yards", "minimum": 100, "maximum": 199, "points": 3 }
}
```

Native rules cover common NFL offense, box-score kicking, sacks, interceptions
and safeties for team D/ST, ESPN yardage bands, and common Yahoo NBA counting
stats. Imports preserve unsupported rules so the calculator can flag them.
Examples include slot-dependent ESPN overrides, long-play or distance bonuses
without matching observations, and D/ST points-allowed tiers that require
separate scoring attribution. A new Sleeper sync records its flat scoring
document as weights with an empty separate modifier list. Older snapshots can
still report an unknown modifier list.

## NBA category leagues

Counting categories sum observed values. Shooting percentages divide total
makes by total attempts across the selected games. A missing make or attempt
blocks the percentage. Zero combined attempts leaves the percentage undefined.
The API includes category direction and coverage for each result. These are
individual contributions. The tool does not calculate team matchup results,
rotisserie standings, what a player actually scored in a past lineup, or
projected scores.

- [Sleeper scoring options](https://support.sleeper.com/en/articles/3998131-what-scoring-options-are-available)
- [ESPN rule IDs maintained by the espn-api community](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/constant.py)
- [Yahoo default fantasy basketball settings](https://help.yahoo.com/kb/sports-rewards-program/default-league-settings-fantasy-basketball-sln6919.html)
- [Yahoo NBA stat ID reference](https://pkg.go.dev/github.com/n-ae/yahoo-fantasy-sports-api-go/v2@v2.2.9/pkg/yahoo#pkg-constants)
