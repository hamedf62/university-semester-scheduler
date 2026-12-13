"""مرحله B: تطبیق جلسات هر بازه به کلاس‌ها.

سه گذر: BOTH → ODD → EVEN. شرط هال در مدل تضمین می‌کند تطبیق وجود دارد.
"""

from collections import defaultdict
from dataclasses import dataclass
from time import monotonic

from ortools.sat.python import cp_model

from app.solver.instance import Instance, Meeting, Room


@dataclass(frozen=True)
class RoomAssignment:
    meeting_key: str
    slot_id: int
    room_id: int


@dataclass
class RoomMatch:
    assignments: list[RoomAssignment]
    status: str


def assign_rooms(instance: Instance, placements: dict, minimize_room_waste: bool = True) -> list[RoomAssignment]:
    return match_rooms(instance, placements, minimize_room_waste).assignments


def match_rooms(instance: Instance, placements: dict, minimize_room_waste: bool = True, seconds: float = 5.0) -> RoomMatch:
    deadline = monotonic() + seconds
    meetings = {m.key: m for m in instance.meetings}
    rooms_by_kind = {}
    for room in instance.rooms:
        rooms_by_kind.setdefault(room.kind, []).append(room)
    for lst in rooms_by_kind.values():
        lst.sort(key=lambda r: (r.capacity, r.id))

    buckets = defaultdict(list)
    for key, slot_id in placements.items():
        meeting = meetings[key]
        buckets[slot_id, meeting.room_kind].append(meeting)

    out = []
    status = 'optimal' if minimize_room_waste else 'disabled'
    for (slot_id, kind), group in sorted(buckets.items()):
        group.sort(key=lambda m: m.key)
        pairs = None
        if minimize_room_waste:
            rooms = [r for r in rooms_by_kind.get(kind, ()) if slot_id not in r.unavailable_slots]
            pairs, proven = _minimum_waste(group, rooms, deadline)
            if not proven:
                status = 'feasible'
        if pairs is None:
            pairs = _match_slot(group, rooms_by_kind, slot_id)
        for meeting, room in pairs:
            out.append(RoomAssignment(meeting.key, slot_id, room.id))
    return RoomMatch(out, status)


def _minimum_waste(group: list[Meeting], rooms: list[Room], deadline: float):
    if len(group) == 1:
        m = group[0]
        for r in rooms:  # sorted by (capacity, id)
            if r.capacity >= m.population:
                return [(m, r)], True
        raise RuntimeError(f'هیچ کلاس مناسبی برای جلسهٔ {m.key} وجود ندارد.')
    if monotonic() >= deadline:
        return None, False
    model = cp_model.CpModel()
    occupancy = defaultdict(list)
    pairs = []
    costs = []
    for m in group:
        choices = []
        for r in rooms:
            if r.capacity < m.population:
                continue
            x = model.new_bool_var('')
            pairs.append((m, r, x))
            choices.append(x)
            costs.append(len(m.weeks) * (r.capacity - m.population) * x)
            for w in m.weeks:
                occupancy[r.id, w].append(x)
        model.add_exactly_one(choices)
    for variables in occupancy.values():
        model.add_at_most_one(variables)
    model.minimize(sum(costs))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = max(0.0, deadline - monotonic())
    status = solver.solve(model)
    if status == cp_model.UNKNOWN:
        return None, False
    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        raise RuntimeError('تطبیق معتبر کلاس‌ها ممکن نشد.')
    return [(m, r) for m, r, x in pairs if solver.value(x)], status == cp_model.OPTIMAL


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
