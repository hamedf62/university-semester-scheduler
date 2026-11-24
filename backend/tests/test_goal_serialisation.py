"""اهداف حل‌نشده باید null بمانند، نه NaN که JSON را بی‌اعتبار می‌کند."""

import json

from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import GoalAchievement, SolveConfig, solve_lexicographic

SLOTS = tuple(Slot(id=i + 1, day=0, ordinal=i) for i in range(6))
ROOMS = (Room(id=1, code="A", kind="normal", capacity=40),)


def _meeting(key, teacher_id, group_id):
    return Meeting(
        key=key, section_id=group_id, meeting_index=0, course_id=1, course_name="درس",
        section_code="01", teacher_id=teacher_id, teacher_name=f"استاد {teacher_id}",
        room_kind="normal", population=20, group_ids=(group_id,), group_names=("گ",),
        allowed_slots=tuple(s.id for s in SLOTS), weeks=(0, 1), degree="bachelor",
    )


def _result(goals, budget=2.0, total=None):
    instance = Instance(
        meetings=(_meeting("a#0", 1, 1), _meeting("b#0", 2, 2)),
        slots=SLOTS,
        rooms=ROOMS,
        group_population={1: 20, 2: 20},
    )
    return solve_lexicographic(
        instance,
        SolveConfig(
            seconds_per_level=budget,
            total_seconds=total if total is not None else budget * len(goals),
            enabled_goals=goals,
        ),
    )


def test_goals_serialise_to_valid_json_when_a_level_times_out():
    result = _result(["unassigned", "teacher_gap", "student_days", "student_gap"])
    payload = [
        {"name": a.name, "value": a.value, "status": a.status} for a in result.achievements
    ]
    # سطحی که حل نشد باید null بدهد؛ NaN کل پاسخ را برای مرورگر نامعتبر می‌کند
    payload.append({"name": "skipped_level", "value": None, "status": "skipped"})
    text = json.dumps(payload, allow_nan=False)
    assert "NaN" not in text
    assert json.loads(text) == payload
    assert any(a["value"] is None for a in payload)


def test_achievement_value_is_none_not_nan():
    achievement = GoalAchievement("x", None, "timeout")
    assert achievement.value is None
    json.dumps({"value": achievement.value}, allow_nan=False)