import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import build_engine
from app.trends.evaluation.archive import Archive, capture
from app.trends.evaluation.validation import evaluate


def read_archive(path):
    data = path.read_bytes()
    return Archive.model_validate_json(data), hashlib.sha256(data).hexdigest()


def save(path, payload):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(payload + "\n")


def main():
    parser = argparse.ArgumentParser(description="Capture and evaluate public trend observations")
    subparsers = parser.add_subparsers(dest="command", required=True)
    record = subparsers.add_parser("capture")
    record.add_argument("--sport", choices=("NBA", "NFL"), required=True)
    record.add_argument("--season", type=int, required=True)
    record.add_argument("--defense", action="store_true")
    record.add_argument("--output", type=Path, required=True)
    compare = subparsers.add_parser("evaluate")
    compare.add_argument("--decision", type=Path, required=True)
    compare.add_argument("--outcomes", type=Path, required=True)
    compare.add_argument("--holdout-from", type=date.fromisoformat, required=True)
    compare.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "capture":
            config = get_settings()
            engine = build_engine(config.database_url)
            try:
                with (
                    engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn,
                    Session(bind=conn) as session,
                ):
                    snapshot = capture(session, args.sport, args.season, args.defense)
            finally:
                engine.dispose()
            save(args.output, snapshot.model_dump_json())
            print(f"Captured {len(snapshot.assets)} public assets")
        else:
            decision, decision_hash = read_archive(args.decision)
            outcomes, outcomes_hash = read_archive(args.outcomes)
            report = evaluate(decision, outcomes, args.holdout_from)
            report["input_sha256"] = {"decision": decision_hash, "outcomes": outcomes_hash}
            save(args.output, json.dumps(report, indent=2, default=str, allow_nan=False))
            print(f"Evaluated {report['groups']['all']['assessed']} matched samples")
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
