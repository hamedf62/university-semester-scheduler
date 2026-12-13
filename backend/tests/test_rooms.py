import pytest

from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.rooms import assign_rooms


def _m(key, pop, kind="normal", weeks=(0, 1)):
    return Meeting(
        key=key, section_id=abs(hash(key)) % 1000, meeting_index=0, course_id=1,
        course_name="درس", section_code="01", teacher_id=1, teacher_name="استاد",
        room_kind=kind, population=pop, group_ids=(1,), group_names=("گ",),
        allowed_slots=(1,), weeks=weeks,
    )


ROOMS = (
    Room(id=1, code="small", kind="normal", capacity=30),
    Room(id=2, code="big", kind="normal", capacity=100),
)
SLOTS = (Slot(id=1, day=0, ordinal=0),)


def test_largest_population_gets_biggest_room():
    instance = Instance(meetings=(_m("a", 20), _m("b", 90)), slots=SLOTS, rooms=ROOMS)
    result = {a.meeting_key: a.room_id for a in assign_rooms(instance, {"a": 1, "b": 1})}
    assert result["a"] == 1
    assert result["b"] == 2


def test_two_both_week_meetings_never_share():
    instance = Instance(meetings=(_m("x", 20), _m("y", 20)), slots=SLOTS, rooms=ROOMS)
    result = {a.meeting_key: a.room_id for a in assign_rooms(instance, {"x": 1, "y": 1})}
    assert result["x"] != result["y"]


def test_odd_and_even_can_share():
    instance = Instance(
        meetings=(_m("odd", 20, weeks=(0,)), _m("even", 20, weeks=(1,))),
        slots=SLOTS,
        rooms=(Room(id=1, code="only", kind="normal", capacity=30),),
    )
    result = assign_rooms(instance, {"odd": 1, "even": 1})
    assert len(result) == 2
    assert {a.room_id for a in result} == {1}


def test_impossible_capacity_raises():
    instance = Instance(meetings=(_m("a", 90), _m("b", 90)), slots=SLOTS, rooms=ROOMS)
    with pytest.raises(RuntimeError):
        assign_rooms(instance, {"a": 1, "b": 1})


@pytest.mark.parametrize('caps, demand', [
    ([30,100], [(10,(0,1)),(20,(0,)),(20,(1,))]),
    ([20,40,100], [(10,(0,1)),(40,(0,)),(40,(1,))]),
    ([20,40,100], [(10,(0,1)),(10,(0,)),(35,(0,)),(90,(1,))]),
])
def test_best_fit_matches_week_weighted_oracle(caps, demand):
    from itertools import product

    rooms = tuple(Room(i,str(i),'normal',cap) for i,cap in enumerate(caps))
    meetings = tuple(_m(str(i),pop,weeks=weeks) for i,(pop,weeks) in enumerate(demand))
    inst = Instance(meetings, SLOTS, rooms)
    def cost(ids):
        occupancy = [(r,w) for r,(_,ws) in zip(ids,demand) for w in ws]
        if len(set(occupancy)) != len(occupancy) or any(caps[r]<p for r,(p,_) in zip(ids,demand)):
            return float('inf')
        return sum(len(ws)*(caps[r]-p) for r,(p,ws) in zip(ids,demand))
    from app.solver.rooms import match_rooms
    matched = match_rooms(inst, {m.key:1 for m in meetings}, minimize_room_waste=True)
    assert matched.status == 'optimal'
    by_key = {a.meeting_key:a.room_id for a in matched.assignments}
    assert cost([by_key[m.key] for m in meetings]) == min(map(cost,product(range(len(caps)),repeat=len(demand))))


def test_room_budget_exhausted_returns_complete_unproven_match():
    from app.solver.rooms import match_rooms
    inst = Instance((_m('a',20),_m('b',90)), SLOTS, ROOMS)
    matched = match_rooms(inst, {'a':1,'b':1}, minimize_room_waste=True, seconds=0)
    assert matched.status == 'feasible'
    assert len({a.room_id for a in matched.assignments}) == 2
