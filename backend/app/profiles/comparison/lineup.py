from collections import Counter, deque

from app.profiles.comparison.schemas import Check, SlotMove

ACTIVE = {"starter", "bench"}


def permits(slot, positions):
    return slot.kind == "bench" or (
        positions is not None
        and slot.eligible_positions is not None
        and (slot.slot in positions or bool(set(positions).intersection(slot.eligible_positions)))
    )


def nba_fit(settings, roster, outgoing, incoming):
    if outgoing is None or incoming is None:
        return Check(key="slot", state="review", detail="Roster fit needs both players"), []
    if outgoing.slot_kind not in ACTIVE:
        return Check(key="slot", state="blocked", detail="Choose an active or bench player"), []
    slots = {
        (slot.kind, slot.slot): slot for slot in settings.roster_slots or [] if slot.kind in ACTIVE
    }
    remaining = [
        entry for entry in roster.entries if entry.id != outgoing.id and entry.slot_kind in ACTIVE
    ]
    occupied = Counter((entry.slot_kind, entry.slot) for entry in remaining)
    original = (outgoing.slot_kind, outgoing.slot)
    if original not in slots or occupied.keys() - slots.keys():
        return Check(key="slot", state="review", detail="Roster slot capacity is incomplete"), []
    if any(count > slots[key].count for key, count in occupied.items()):
        return Check(key="slot", state="blocked", detail="Roster exceeds saved slot capacity"), []
    if occupied[original] >= slots[original].count:
        return Check(key="slot", state="blocked", detail="Vacated slot exceeds saved capacity"), []
    if not incoming.eligible_positions:
        return Check(
            key="slot", state="review", detail="Incoming player eligibility is missing"
        ), []

    # Follow the vacant slot. Moving an eligible occupant into it creates a vacancy
    # in their old slot. Breadth-first search finds a fit with the fewest moves.
    open_slots = [key for key, slot in slots.items() if occupied[key] < slot.count]
    queue = deque((key, []) for key in open_slots)
    visited = set(open_slots)
    while queue:
        key, moves = queue.popleft()
        slot = slots[key]
        if permits(slot, incoming.eligible_positions):
            detail = f"Replacement fits {slot.slot}"
            if moves:
                detail += " after the listed lineup changes"
            return Check(key="slot", state="verified", detail=detail), [
                *moves,
                SlotMove(player=incoming.name, from_slot=None, to_slot=slot.slot),
            ]
        for entry in remaining:
            old = (entry.slot_kind, entry.slot)
            if old not in visited and permits(slot, entry.eligible_positions):
                visited.add(old)
                queue.append(
                    (
                        old,
                        [
                            *moves,
                            SlotMove(player=entry.name, from_slot=entry.slot, to_slot=slot.slot),
                        ],
                    )
                )
    if any(not entry.eligible_positions for entry in remaining) or any(
        slot.kind == "starter" and slot.eligible_positions is None for slot in slots.values()
    ):
        return Check(key="slot", state="review", detail="Roster eligibility is incomplete"), []
    return Check(
        key="slot", state="blocked", detail="No eligible roster slot after reassignment"
    ), []
