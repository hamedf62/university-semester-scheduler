"""آزمون پایداری سطوح لغوی: نبود جواب در سطح اول نباید خروجی چرند بدهد."""

import pytest

from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import SolveConfig, solve_lexicographic

SLOTS = (Slot(id=1, day=0, ordinal=0),)
ROOMS = (Room(id=1, code="A", kind="normal", capacity=40),)


def _meeting(key, teacher_id):
    return Meeting(
        key=key, section_id=1, meeting_index=0, course_id=1, course_name="درس",
        section_code="01", teacher_id=teacher_id, teacher_name=f"استاد {teacher_id}",
        room_kind="normal", population=20, group_ids=(1,), group_names=("گ",),
        allowed_slots=(1,), weeks=(0, 1), degree="bachelor",
    )


def test_zero_budget_raises_instead_of_returning_empty_schedule():
    """رگرسیون: اگر سطح اول ناموفق باشد، سطوح بعدی همه را «تخصیص‌نیافته» می‌کردند."""
    instance = Instance(
        meetings=(_meeting("a#0", 1), _meeting("b#0", 1)),
        slots=SLOTS,
        rooms=ROOMS,
        group_population={1: 30},
    )
    with pytest.raises(RuntimeError, match="جواب شدنی"):
        solve_lexicographic(
            instance,
            SolveConfig(seconds_per_level=0.0, total_seconds=0.0, enabled_goals=["unassigned"]),
        )


def test_feasible_conflict_still_assigns_one():
    instance = Instance(
        meetings=(_meeting("a#0", 1), _meeting("b#0", 1)),
        slots=SLOTS,
        rooms=ROOMS,
        group_population={1: 30},
    )
    result = solve_lexicographic(
        instance, SolveConfig(seconds_per_level=5, enabled_goals=["unassigned"])
    )
    assert result.assigned_count == 1
    assert len(result.unassigned) == 1


def test_worker_count_is_positive():
    assert SolveConfig().worker_count() >= 1
    assert SolveConfig(workers=4).worker_count() == 4


@pytest.mark.parametrize('case', ['group', 'teacher_load', 'closed_room', 'daily_limit'])
def test_coverage_only_fallback_respects_hard_limits(case):
    from dataclasses import replace

    a = _meeting('a', 1)
    b = replace(a, key='b', teacher_id=2, section_id=2)
    slots = SLOTS + (Slot(id=2, day=0, ordinal=1),)
    rooms = ROOMS + (Room(id=2, code='B', kind='normal', capacity=40),)
    limits = {}
    if case == 'teacher_load':
        b = replace(b, teacher_id=1, allowed_slots=(2,))
        limits = {1: 1}
    elif case == 'closed_room':
        b = replace(b, group_ids=())
        rooms = (rooms[0], replace(rooms[1], unavailable_slots=frozenset({1})))
    elif case == 'daily_limit':
        b = replace(b, section_id=1, allowed_slots=(2,))
    instance = Instance((a, b), slots, rooms, teacher_max_sessions=limits, max_sessions_per_day_per_section=2)
    result = solve_lexicographic(instance, SolveConfig(total_seconds=0.5, enabled_goals=['unassigned']))
    assert result.assigned_count == (2 if case == 'daily_limit' else 1)


def test_weekly_teacher_limit_allows_alternating_weeks():
    from dataclasses import replace
    a = replace(_meeting('a', 1), weeks=(0,))
    b = replace(a, key='b', section_id=2, weeks=(1,))
    instance = Instance((a,b), SLOTS, ROOMS, teacher_max_sessions={1:1})
    result = solve_lexicographic(instance, SolveConfig(enabled_goals=['unassigned']))
    assert result.assigned_count == 2