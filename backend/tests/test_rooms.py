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
