from app.profiles.comparison.schemas import Check


def roster_slot(settings, roster, outgoing, incoming):
    if outgoing is None or incoming is None:
        return Check(key="slot", state="review", detail="Roster fit needs both players")
    if outgoing.slot_kind not in ("starter", "bench"):
        return Check(
            key="slot", state="blocked", detail="Choose a player in an active or bench slot"
        )
    matching = [
        slot
        for slot in settings.roster_slots or []
        if (slot.kind, slot.slot) == (outgoing.slot_kind, outgoing.slot)
    ]
    if not matching:
        return Check(key="slot", state="review", detail="The vacated slot capacity is unknown")
    slot = matching[0]
    occupied = sum(
        (entry.slot_kind, entry.slot) == (slot.kind, slot.slot) for entry in roster.entries
    )
    if occupied > slot.count or outgoing.slot_index > slot.count:
        return Check(
            key="slot", state="blocked", detail="The roster exceeds its saved slot capacity"
        )
    positions = incoming.eligible_positions
    if not positions or (slot.kind == "starter" and slot.eligible_positions is None):
        return Check(key="slot", state="review", detail="Provider position eligibility is missing")
    if slot.kind == "starter" and not (
        slot.slot in positions or set(slot.eligible_positions or []).intersection(positions)
    ):
        return Check(
            key="slot",
            state="blocked",
            detail="Incoming player cannot fill the vacated starter slot",
        )
    return Check(key="slot", state="verified", detail=f"One-for-one replacement fits {slot.slot}")


def acquisition_limit(key, label, limit, used):
    if limit is None:
        return Check(key=key, state="review", detail=f"{label} acquisition limit is unknown")
    if limit.maximum is None:
        return Check(key=key, state="verified", detail=f"{label} acquisitions are unlimited")
    if limit.maximum == 0 or (used is not None and used >= limit.maximum):
        return Check(key=key, state="blocked", detail=f"{label} acquisition limit is exhausted")
    if used is None:
        return Check(
            key=key, state="review", detail=f"{label} limit is {limit.maximum}; usage is unknown"
        )
    return Check(
        key=key, state="verified", detail=f"{label} acquisitions used: {used} of {limit.maximum}"
    )


def transaction_checks(settings, waiver_state, incoming_status):
    transactions = settings.transactions
    details = transactions.details or {} if transactions else {}
    result = []
    if details.get("disable_adds") in (True, 1):
        result.append(
            Check(key="adds", state="blocked", detail="League settings disable acquisitions")
        )
    result.append(
        acquisition_limit(
            "weekly_limit", "Weekly", transactions.weekly_add_limit if transactions else None, None
        )
    )
    result.append(
        acquisition_limit(
            "season_limit",
            "Season",
            transactions.season_add_limit if transactions else None,
            waiver_state.acquisitions if waiver_state else None,
        )
    )
    if incoming_status == "waivers":
        waivers = settings.waivers
        mode = waivers.mode if waivers else None
        if mode == "faab":
            rules = waivers.details or {}
            budget = rules.get("acquisitionBudget", rules.get("faab_budget"))
            spent = waiver_state.waiver_budget_used if waiver_state else None
            if type(budget) is int and spent is not None and 0 <= spent <= budget:
                detail = f"Waiver claim requires a bid; saved budget remaining: {budget - spent}"
            else:
                detail = "Waiver claim requires a bid; remaining budget is unknown"
        elif mode in ("rolling", "priority"):
            rank = waiver_state.waiver_position if waiver_state else None
            detail = (
                f"Waiver claim required; saved priority: {rank if rank is not None else 'unknown'}"
            )
        else:
            detail = "Waiver claim required; the applicable waiver rules need verification"
        result.append(Check(key="waivers", state="review", detail=detail))
    return result
