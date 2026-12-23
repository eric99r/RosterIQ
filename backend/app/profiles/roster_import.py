"""Preview a version 1 roster JSON document or apply it with --apply."""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from app.core.config import get_settings
from app.db import build_engine, build_session_factory
from app.profiles.roster_schemas import RosterImport
from app.profiles.roster_service import apply_snapshot, preview
from app.profiles.service import InvalidProfile, ProfileConflict

MAX_BYTES = 5 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        with args.file.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Roster file exceeds 5 MiB")
        data = RosterImport.model_validate_json(raw)
    except ValidationError as error:
        for row in error.errors(include_input=False, include_url=False, include_context=False):
            print(".".join(map(str, row["loc"])), row["msg"], file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print("Could not read roster JSON file", file=sys.stderr)
        return 1
    engine = build_engine(get_settings().database_url)
    try:
        with build_session_factory(engine)() as session:
            result = apply_snapshot(session, data) if args.apply else preview(session, data)
            print(result.model_dump_json(indent=2))
    except (InvalidProfile, ProfileConflict) as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
