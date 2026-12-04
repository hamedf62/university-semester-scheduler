from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.rooms import assign_rooms
from app.solver.solve import SolveConfig, solve_lexicographic
from app.solver.validate import blocking_count, validate

SLOTS = (
    Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1),
    Slot(id=3, day=0, ordinal=2), Slot(id=4, day=0, ordinal=3),
    Slot(id=5, day=1, ordinal=0), Slot(id=6, day=1, ordinal=1),
)
ROOMS = (
    Room(id=1, code="A", kind="normal", capacity=40),
    Room(id=2, code="B", kind="normal", capacity=40),
)


def _m(key, section_id, teacher_id, group_id, slots, weeks=(0, 1), degree="bachelor"):
    return Meeting(
        key=key, section_id=section_id, meeting_index=0, course_id=section_id,
        course_name=f"درس {section_id}", section_code="01",
        teacher_id=teacher_id, teacher_name=f"استاد {teacher_id}",
        room_kind="normal", population=20,
        group_ids=(group_id,), group_names=(f"گروه {group_id}",),
        allowed_slots=slots, weeks=weeks, degree=degree,
    )


def _solve(meetings, slots=SLOTS, rooms=ROOMS, goals=None):
    instance = Instance(
        meetings=tuple(meetings), slots=slots, rooms=rooms,
        group_population={g: 30 for m in meetings for g in m.group_ids},
    )
    config = SolveConfig(seconds_per_level=10)
    if goals:
        config.enabled_goals = goals
    return solve_lexicographic(instance, config)


def test_all_assigned():
    result = _solve([
        _m("a#0", 1, 1, 1, tuple(s.id for s in SLOTS)),
        _m("b#0", 2, 2, 2, tuple(s.id for s in SLOTS)),
    ])
    assert result.assigned_count == 2
    assert result.unassigned == []


def test_teacher_gap_zero_when_packable():
    result = _solve([
        _m("a#0", 1, 1, 1, (1, 2, 3, 4)),
        _m("b#0", 2, 1, 2, (1, 2, 3, 4)),
    ], slots=SLOTS[:4])
    assert sorted(result.placements.values()) in ([1, 2], [2, 3], [3, 4])
    assert result.bindings["teacher_gap"] == 0


def test_students_packed_into_one_day():
    result = _solve([_m(f"m{i}#0", i, i, 1, tuple(s.id for s in SLOTS)) for i in (1, 2, 3)])
    days = {next(s for s in SLOTS if s.id == sid).day for sid in result.placements.values()}
    assert days == {0}
    assert result.bindings["student_days"] == 30


def test_unavoidable_conflict():
    single = (Slot(id=9, day=2, ordinal=0),)
    result = _solve(
        [_m("a#0", 1, 1, 1, (9,)), _m("b#0", 2, 1, 2, (9,))], slots=single
    )
    assert result.assigned_count == 1
    assert len(result.unassigned) == 1
    assert result.bindings["unassigned"] == 1


def test_room_capacity_prevents_double_booking():
    """رگرسیون: آستانه‌های هال باید جمعیت جلسات را هم شامل شوند."""
    instance = Instance(
        meetings=(
            _m("a#0", 1, 1, 1, tuple(s.id for s in SLOTS)),
            _m("b#0", 2, 2, 2, tuple(s.id for s in SLOTS)),
        ),
        slots=SLOTS,
        rooms=(Room(id=1, code="only", kind="normal", capacity=40),),
        group_population={1: 20, 2: 20},
    )
    result = solve_lexicographic(
        instance, SolveConfig(seconds_per_level=5, enabled_goals=["unassigned", "teacher_gap"])
    )
    used = list(result.placements.values())
    assert len(used) == len(set(used)), used


def test_validate_detects_missing_teacher():
    instance = Instance(
        meetings=(_m("a#0", 1, None, 1, (1,)),),
        slots=SLOTS, rooms=ROOMS,
    )
    problems = validate(instance)
    assert "no_teacher" in {p.code for p in problems}
    # گروه درس بدون استاد مسدودکننده است: «دروس بدون استاد» در این سامانه
    # معنا ندارد و برنامه‌ریزی پیش از انتخاب استاد شروع نمی‌شود.
    assert blocking_count(problems) == 1
    assert [p for p in problems if p.code == "no_teacher"][0].severity == "blocking"
