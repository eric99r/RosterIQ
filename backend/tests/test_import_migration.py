import os
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requires disposable PostgreSQL")
def test_import_history_migration_preserves_catalog():
    schema = f"import_test_{uuid4().hex}"
    admin = create_engine(os.environ["TEST_DATABASE_URL"])
    url = make_url(os.environ["TEST_DATABASE_URL"]).update_query_dict(
        {"options": f"-csearch_path={schema}"}
    )
    engine = create_engine(url)
    env = {**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)}

    def migrate(direction, revision):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", direction, revision],
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr

    try:
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))
        migrate("upgrade", "0001")
        with engine.begin() as connection:
            connection.execute(
                text("""
                INSERT INTO players (id, provider, provider_player_id, name, sport)
                VALUES (:id, 'test', '0001', 'Example', 'NFL')
            """),
                {"id": uuid4()},
            )
        migrate("upgrade", "0002")
        with engine.connect() as connection:
            before = [
                dict(row)
                for row in connection.execute(text("SELECT * FROM provider_identities")).mappings()
            ]
        migrate("upgrade", "0003")
        with engine.begin() as connection:
            connection.execute(
                text("""
                INSERT INTO import_runs
                (id, source, dataset, scope, status, started_at, ended_at, fetch_mode,
                 rows_seen, rows_written, rows_skipped)
                VALUES (:id, 'test', 'players', 'NFL', 'SUCCEEDED', now(), now(), 'file', 1, 1, 0)
            """),
                {"id": uuid4()},
            )
        migrate("upgrade", "0004")
        with engine.begin() as connection:
            identity = connection.scalar(text("SELECT id FROM provider_identities LIMIT 1"))
            connection.execute(
                text(
                    "INSERT INTO nfl_athletes (gsis_id, identity_id, name) "
                    "VALUES ('00-test', :id, 'Example')"
                ),
                {"id": identity},
            )
            connection.execute(
                text(
                    "INSERT INTO nfl_games (game_id, season, season_type, week, "
                    "gameday, home_team, away_team) VALUES "
                    "('2026_01_KC_BAL', 2026, 'REG', 1, '2026-09-10', 'BAL', 'KC')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO nfl_logs (gsis_id, game_id, season, season_type, "
                    "week, team, opponent, position, stats) VALUES "
                    "('00-test', '2026_01_KC_BAL', 2026, 'REG', 1, 'KC', 'BAL', 'QB', '{}')"
                )
            )
            assert connection.scalar(text("SELECT count(*) FROM import_runs")) == 1
        migrate("downgrade", "0003")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM import_runs")) == 1
            assert connection.scalar(text("SELECT count(*) FROM provider_identities")) == len(
                before
            )
        migrate("upgrade", "0004")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM nfl_logs")) == 0
        migrate("downgrade", "0002")
        migrate("upgrade", "0003")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM players")) == 1
            assert connection.scalar(text("SELECT count(*) FROM import_runs")) == 0
            assert [
                dict(row)
                for row in connection.execute(text("SELECT * FROM provider_identities")).mappings()
            ] == before
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True, if_exists=True))
        admin.dispose()
