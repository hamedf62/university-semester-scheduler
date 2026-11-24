from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.metrics import compute_metrics


def _m(key, section_id, teacher_id, group_ids, weeks=(0, 1), pop=20):
    return Meeting(
        key=key, section_id=section_id, meeting_index=0, course_id=section_id,
        course_name="درس", section_code="01", teacher_id=teacher_id, teacher_name="استاد",
        room_kind="normal", population=pop, group_ids=group_ids,
        group_names=tuple(str(g) for g in group_ids), allowed_slots=(1, 2, 3), weeks=weeks,
    )


def test_contiguous_has_zero_gap():
    slots = (
        Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1), Slot(id=3, day=0, ordinal=2),
    )
    instance = Instance(
        meetings=(_m("a", 1, 1, (1,)), _m("b", 2, 1, (2,))),
        slots=slots,
        rooms=(Room(id=1, code="A", kind="normal", capacity=40),),
        group_population={1: 30, 2: 30},
    )
    metrics = compute_metrics(instance, {"a": 1, "b": 2})
    assert metrics.teacher_gap_units == 0
    assert metrics.teacher_presence_days == 1
    assert metrics.student_presence_days == 60


def test_one_empty_slot_counts_two_hours_per_week():
    slots = (
        Slot(id=1, day=0, ordinal=0), Slot(id=2, day=0, ordinal=1), Slot(id=3, day=0, ordinal=2),
    )
    instance = Instance(
        meetings=(_m("a", 1, 1, (1,)), _m("b", 2, 1, (2,))),
        slots=slots,
        rooms=(Room(id=1, code="A", kind="normal", capacity=40),),
        group_population={1: 30, 2: 30},
    )
    metrics = compute_metrics(instance, {"a": 1, "b": 3})
    assert metrics.teacher_gap_units == 8
    assert metrics.as_dict()["teacher_gap_hours"] == 4.0
