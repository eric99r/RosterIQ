"""Run with python -m app.providers.import_players [--file snapshot.json]."""

import argparse
import json
import sys
from pathlib import Path
from urllib.error import URLError

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db import build_engine, build_session_factory
from app.imports.sleeper import TrackedImportError, run_import
from app.providers.eligibility import load_eligibility


def main() -> int:
    parser = argparse.ArgumentParser(description="Import Sleeper NFL players (cached for 24h)")
    parser.add_argument(
        "--file", type=Path, help="Import a saved Sleeper JSON snapshot without HTTP"
    )
    parser.add_argument("--cache", type=Path, default=Path(".local/sleeper-nfl.json"))
    parser.add_argument("--season", type=int, required=True, help="NFL season start year")
    parser.add_argument(
        "--activity-file",
        type=Path,
        required=False,
        help="Current-season nflverse players.csv (GSIS IDs and last_season)",
    )
    parser.add_argument(
        "--prune-obsolete",
        action="store_true",
        help="Also remove confirmed obsolete, isolated seed records in the same transaction",
    )
    parser.add_argument(
        "--existing-only", action="store_true", help="Refresh roster evidence for existing players"
    )
    args = parser.parse_args()
    if not args.activity_file and not args.existing_only:
        parser.error("--activity-file is required for catalog seeding")
    if args.existing_only and args.prune_obsolete:
        parser.error("Cannot prune in evidence-only mode")
    if args.existing_only and not args.file and args.season != get_settings().nfl_season:
        parser.error("Roster evidence requires the configured current NFL season")
    engine = None
    try:
        eligibility = (
            load_eligibility(args.activity_file, args.season) if args.activity_file else None
        )
        engine = build_engine(get_settings().database_url)
        result = run_import(
            build_session_factory(engine),
            args.file or args.cache,
            offline=args.file is not None,
            eligibility=eligibility,
            prune_obsolete=args.prune_obsolete,
            existing_only=args.existing_only,
            roster_season=args.season if args.existing_only and not args.file else None,
        )
        print(json.dumps(result))
        return 0
    except (TrackedImportError, OSError, URLError, ValueError):
        print("Import failed; inspect import history for the sanitized outcome", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Import failed: database error; transaction rolled back", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
