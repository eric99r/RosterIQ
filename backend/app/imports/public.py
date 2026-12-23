"""Public import history is restricted to registered statistical datasets and scopes."""

from sqlalchemy import and_, or_

from app.imports.models import ImportRun

SEASON_SCOPES = tuple(str(year) for year in range(2023, 2101))
PUBLIC_DATASETS = {
    ("sleeper", "players"): ("NFL",),
    ("nflverse", "weekly_stats"): SEASON_SCOPES,
    ("nflverse", "team_defense_stats"): SEASON_SCOPES,
    ("sportsdataverse", "nba_player_boxscores"): SEASON_SCOPES,
}


def public_history():
    return or_(
        *(
            and_(
                ImportRun.source == source,
                ImportRun.dataset == dataset,
                ImportRun.scope.in_(scopes),
            )
            for (source, dataset), scopes in PUBLIC_DATASETS.items()
        )
    )


def is_public(source, dataset, scope):
    return scope in PUBLIC_DATASETS.get((source, dataset), ())
