"""مرحله B: تطبیق جلسات هر بازه به کلاس‌ها.

سه گذر: BOTH → ODD → EVEN. شرط هال در مدل تضمین می‌کند تطبیق وجود دارد.
"""

from dataclasses import dataclass

from app.solver.instance import Instance, Meeting, Room


@dataclass(frozen=True)
class RoomAssignment:
    meeting_key: str
    slot_id: int
    room_id: int


def assign_rooms(instance: Instance, placements: dict) -> list[RoomAssignment]:
    meetings = {m.key: m for m in instance.meetings}
    rooms_by_kind = {}
    for room in instance.rooms:
        rooms_by_kind.setdefault(room.kind, []).append(room)
    for lst in rooms_by_kind.values():
        lst.sort(key=lambda r: r.capacity)

    by_slot = {}
    for key, slot_id in placements.items():
        by_slot.setdefault(slot_id, []).append(key)

    out = []
    for slot_id, keys in by_slot.items():
        for meeting, room in _match_slot([meetings[k] for k in keys], rooms_by_kind, slot_id):
            out.append(RoomAssignment(meeting.key, slot_id, room.id))
    return out


def _match_slot(meetings, rooms_by_kind, slot_id):
    both = [m for m in meetings if len(m.weeks) == 2]
    odd = [m for m in meetings if m.weeks == (0,)]
    even = [m for m in meetings if m.weeks == (1,)]

    result = []
    banned = set()

    for room, meeting in _bipartite(both, rooms_by_kind, slot_id, banned).items():
        result.append((meeting, room))
        banned.add(room.id)
    for group in (odd, even):
        for room, meeting in _bipartite(group, rooms_by_kind, slot_id, banned).items():
            result.append((meeting, room))
    return result


def _bipartite(meetings, rooms_by_kind, slot_id, banned):
    holder = {}

    def candidates(meeting):
        return [
            r
            for r in rooms_by_kind.get(meeting.room_kind, [])
            if r.capacity >= meeting.population
            and slot_id not in r.unavailable_slots
            and r.id not in banned
        ]

    def augment(meeting, visited):
        for room in candidates(meeting):
            if room.id in visited:
                continue
            visited.add(room.id)
            current = holder.get(room.id)
            if current is None or augment(current, visited):
                holder[room.id] = meeting
                return True
        return False

    for meeting in sorted(meetings, key=lambda m: (-m.population, m.key)):
        if not augment(meeting, set()):
            raise RuntimeError(
                f"تطبیق کلاس برای جلسهٔ {meeting.key} در بازهٔ {slot_id} شکست خورد."
            )

    return {
        next(r for r in rooms_by_kind[holder[r_id].room_kind] if r.id == r_id): meeting
        for r_id, meeting in holder.items()
    }
