"""هم‌خوانی فرمول پایتونی اهداف با عبارت‌های CP-SAT.

قید «از این بدتر نشو» بر پایهٔ `goal_value` بنا شده است؛ اگر این تابع با
مدل اختلاف داشته باشد، سطح‌ها بی‌صدا خراب می‌شوند و گزارش «بهینه» دروغ
می‌شود. این تست همان شکاف را می‌بندد.
"""

from app.solver.goals import DEFAULT_ORDER, goal_value
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import SolveConfig, solve_lexicographic

SLOTS = (
    Slot(id=1, day=0, ordinal=0),
    Slot(id=2, day=0, ordinal=1),
    Slot(id=3, day=0, ordinal=2),
    Slot(id=4, day=0, ordinal=3),
    Slot(id=5, day=1, ordinal=0),
    Slot(id=6, day=1, ordinal=1),
)
ROOMS = (
    Room(id=1, code="A", kind="normal", capacity=40),
    Room(id=2, code="B", kind="normal", capacity=40),
)


def _m(key, section_id, teacher_id, group_id, slots, weeks=(0, 1), degree="bachelor", index=0):
    return Meeting(
        key=key,
        section_id=section_id,
        meeting_index=index,
        course_id=section_id,
        course_name=f"درس {section_id}",
        section_code="01",
        teacher_id=teacher_id,
        teacher_name=f"استاد {teacher_id}",
        room_kind="normal",
        population=20,
        group_ids=(group_id,),
        group_names=(f"گروه {group_id}",),
        allowed_slots=slots,
        weeks=weeks,
        degree=degree,
    )


def _instance():
    meetings = (
        _m("a#0", 1, 1, 1, (1, 2, 3), index=0),
        _m("a#1", 1, 1, 1, (5, 6), index=1),
        _m("b#0", 2, 2, 2, (1, 2, 3, 4, 5, 6), degree="master"),
        _m("c#0", 3, 1, 3, (3, 4, 6), weeks=(0,)),
    )
    return Instance(
        meetings=meetings,
        slots=SLOTS,
        rooms=ROOMS,
        group_population={1: 30, 2: 25, 3: 40},
        teacher_max_sessions={1: 20, 2: 20},
    )


def test_goal_value_matches_solver_objective():
    instance = _instance()
    result = solve_lexicographic(
        instance, SolveConfig(seconds_per_level=10, enabled_goals=DEFAULT_ORDER)
    )
    for name in DEFAULT_ORDER:
        assert name in result.bindings, name
        assert goal_value(instance, name, result.placements) == result.bindings[name], name


def test_goal_value_counts_gap_between_first_and_last():
    instance = _instance()
    positions = {"a#0": 1, "a#1": 6, "b#0": 4, "c#0": 3}
    # استاد ۱ روز شنبه بازه‌های ۰ و ۲ را دارد → یک بازهٔ خالی (۱) و
    # روز یکشنبه فقط بازهٔ ۱ → بدون شکاف.
    assert goal_value(instance, "teacher_gap", positions) == 4


def test_goal_value_reports_unassigned():
    instance = _instance()
    assert goal_value(instance, "unassigned", {}) == 4
    assert goal_value(instance, "noon", {"a#0": 3}) == 1


def test_gap_priority_prefers_contiguous_even_if_middle_unavailable():
    from app.solver.metrics import compute_metrics
    inst = Instance((_m('a', 1, 1, 1, (1,)), _m('b', 2, 1, 2, (2, 4))), SLOTS, ROOMS)
    separated = {'a': 1, 'b': 4}
    assert compute_metrics(inst, separated).as_dict()['teacher_gap_hours'] == 8
    result = solve_lexicographic(inst, SolveConfig(enabled_goals=['unassigned','teacher_gap']))
    assert result.placements == {'a': 1, 'b': 2}


def test_student_day_gaps_prefers_consecutive_days():
    from app.solver.metrics import compute_metrics
    three_day_slots = (
        Slot(id=1, day=0, ordinal=0),
        Slot(id=2, day=1, ordinal=0),
        Slot(id=3, day=2, ordinal=0),
    )
    inst = Instance(
        meetings=(_m("a", 1, 1, 1, (1,)), _m("b", 2, 2, 1, (2, 3))),
        slots=three_day_slots,
        rooms=ROOMS,
        group_population={1: 25},
    )
    assert goal_value(inst, "student_day_gaps", {"a": 1, "b": 3}) == 25
    assert goal_value(inst, "student_day_gaps", {"a": 1, "b": 2}) == 0
    result = solve_lexicographic(
        inst, SolveConfig(enabled_goals=["unassigned", "student_days", "student_day_gaps"])
    )
    assert result.placements == {"a": 1, "b": 2}
    assert compute_metrics(inst, result.placements).as_dict()["student_day_gaps"] == 0