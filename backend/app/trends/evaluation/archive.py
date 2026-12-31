from dataclasses import asdict
from datetime import UTC, date, timedelta
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, FiniteFloat, model_validator
from sqlalchemy import func, select

from app.imports.service import freshness, utc
from app.nfl.positions import FANTASY_POSITIONS
from app.trends.calculation import DEFENSE_RULE_VERSION, RULE_VERSION, Observation
from app.trends.service import observation_groups


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid")

    game_id: str
    gameday: date
    stats: dict[str, FiniteFloat | None]
    position: str
    team: str
    played: bool | None
    team_counts: dict[str, FiniteFloat | None] | None = None

    def observation(self):
        return Observation(**self.model_dump())


class Archive(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    kind: Literal["observed", "synthetic"]
    captured_at: AwareDatetime
    sport: Literal["NBA", "NFL"]
    season: int
    defense: bool
    source: str
    dataset: str
    namespace: str
    import_observed_at: AwareDatetime | None
    rule_version: str
    assets: dict[str, list[Row]]

    @property
    def capture_day(self):
        return self.captured_at.astimezone(UTC).date()

    @model_validator(mode="after")
    def check_evidence(self):
        if self.defense and self.sport != "NFL":
            raise ValueError("Team defense is NFL only")
        if self.import_observed_at and self.import_observed_at > self.captured_at:
            raise ValueError("Import evidence is newer than the capture")
        if not self.assets:
            raise ValueError("The archive has no public observations")
        for rows in self.assets.values():
            if (
                not rows
                or len({row.game_id for row in rows}) != len(rows)
                or any(row.gameday >= self.capture_day for row in rows)
            ):
                raise ValueError("Archive contains duplicate games or games at/after capture day")
        return self


def capture(session, sport, season, defense):
    if defense and sport != "NFL":
        raise ValueError("Team defense is NFL only")
    captured_at = utc(session.scalar(select(func.now())))
    groups, source, dataset, namespace = observation_groups(
        session,
        sport=sport,
        season=season,
        kind="REG",
        as_of=captured_at.date() - timedelta(days=1),
        position="D/ST" if defense else "",
    )
    status = freshness(session, source=source, dataset=dataset, scope=str(season))
    last_success = status["last_successful_run"] or {}
    source_at = last_success.get("source_as_of") or last_success.get("fetched_at")
    assets = {}
    for asset_id, group in groups.items():
        ordered = sorted(
            group["observations"], key=lambda row: (row.gameday, row.game_id), reverse=True
        )
        latest = next((row for row in ordered if row.played is True), ordered[0])
        if sport == "NBA" or defense or latest.position in FANTASY_POSITIONS:
            rows = []
            for row in ordered:
                data = asdict(row)
                if row.team_counts is not None:
                    data["team_counts"] = {
                        field: row.team_counts.get(field)
                        for field in ("attempts", "carries", "targets")
                    }
                rows.append(Row(**data))
            assets[asset_id] = rows
    return Archive(
        kind="observed",
        captured_at=captured_at,
        sport=sport,
        season=season,
        defense=defense,
        source=source,
        dataset=dataset,
        namespace=namespace,
        import_observed_at=source_at,
        rule_version=DEFENSE_RULE_VERSION if defense else RULE_VERSION,
        assets=assets,
    )
