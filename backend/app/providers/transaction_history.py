"""Common timestamp and page handling for normalized provider history."""

from datetime import UTC, datetime, timedelta

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def timestamp(value):
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError("Invalid provider transaction timestamp")
    try:
        return EPOCH + timedelta(milliseconds=value)
    except OverflowError as error:
        raise ValueError("Invalid provider transaction timestamp") from error


def transaction_page(rows, season, week, limit, offset, resolve_names):
    observed_at = datetime.now(UTC)
    ordered = sorted(
        rows,
        key=lambda row: (row["updated_at"] or row["created_at"] or EPOCH, row["transaction_id"]),
        reverse=True,
    )
    page = ordered[offset : offset + limit]
    ids = {key for row in page for field in ("adds", "drops") for key in row[field]}
    ids.update(move["provider_player_id"] for row in page for move in row.get("lineup_moves", []))
    names = resolve_names(ids) if ids else {}
    items = []
    for row in page:
        item = {**row}
        for field in ("adds", "drops"):
            item[field] = [
                {"provider_player_id": key, "name": names.get(key)} for key in row[field]
            ]
        if "lineup_moves" in row:
            item["lineup_moves"] = [
                {**move, "name": names.get(move["provider_player_id"])}
                for move in row["lineup_moves"]
            ]
        items.append(item)
    return {
        "season": season,
        "week": week,
        "observed_at": observed_at,
        "items": items,
        "total": len(rows),
        "offset": offset,
        "next_offset": offset + limit if offset + limit < len(rows) else None,
    }
