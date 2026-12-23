from alembic import context

from app.core.config import get_settings
from app.db import Base, build_engine
from app.identities import models as identity_models  # noqa: F401
from app.imports import models as import_models  # noqa: F401
from app.nba import models as nba_models  # noqa: F401
from app.nfl import models as nfl_models  # noqa: F401
from app.players import models  # noqa: F401 -- register model metadata
from app.profiles import models as profile_models  # noqa: F401
from app.profiles import roster_models  # noqa: F401
from app.profiles import yahoo_models  # noqa: F401

target_metadata = Base.metadata

if context.is_offline_mode():
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = build_engine(get_settings().database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
