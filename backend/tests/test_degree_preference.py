from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import SolveConfig, solve_lexicographic

SLOTS = tuple(Slot(id=i + 1, day=0, ordinal=i, weight=4) for i in range(6))
ROOMS = (Room(id=1, code="A", kind="normal", capacity=40),)


def _m(key, sid, degree):
    return Meeting(
        key=key, section_id=sid, meeting_index=0, course_id=sid,
        course_name="درس", section_code="01", teacher_id=sid, teacher_name="استاد",
        room_kind="normal", population=20, group_ids=(sid,), group_names=("گ",),
        allowed_slots=tuple(range(1, 7)), weeks=(0, 1), degree=degree,
    )


def _solve(degrees, goals):
    meetings = [_m(f"{d[0]}{i}", i, d) for i, d in enumerate(degrees)]
    instance = Instance(
        meetings=tuple(meetings), slots=SLOTS, rooms=ROOMS,
        group_population={i: 30 for i in range(len(degrees))},
    )
    result = solve_lexicographic(
        instance, SolveConfig(seconds_per_level=10, enabled_goals=goals)
    )
    return sorted(instance.slot_by_id(v).ordinal for v in result.placements.values())


GOALS = ["unassigned", "teacher_gap", "slot_preference"]


def test_bachelor_prefers_morning():
    assert _solve(["bachelor"], GOALS) in ([0], [1])


def test_master_prefers_evening():
    assert _solve(["master"], GOALS) in ([4], [5])


def test_two_bachelors_take_both_morning_slots():
    assert _solve(["bachelor", "bachelor"], GOALS) == [0, 1]


def test_two_masters_take_both_evening_slots():
    assert _solve(["master", "master"], GOALS) == [4, 5]


def test_noon_is_last_resort():
    for degree in ("bachelor", "master"):
        slots = _solve([degree] * 6, GOALS)
        assert slots == [0, 1, 2, 3, 4, 5]
