"""پیش‌بررسی: استاد غیرفعال هشدار می‌دهد، ولی برنامه را قفل نمی‌کند.

غیرفعال‌شدنِ خودکار (نیامدن در دریافت کامل گلستان) نباید ترمِ در حال اجرا را
ناگهان غیرقابل‌حل کند. کاربر باید هشدار ببیند و اگر استاد واقعاً تدریس
می‌کند او را دوباره فعال کند.
"""

from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.validate import WARNING, validate


def _instance(*, inactive: bool) -> Instance:
    slot = Slot(id=1, day=0, ordinal=1)
    meeting = Meeting(
        key="1#0",
        section_id=1,
        meeting_index=0,
        course_id=1,
        course_name="مبانی مدیریت",
        section_code="01",
        teacher_id=3,
        teacher_name="حمید رضایی",
        room_kind="normal",
        population=20,
        group_ids=(1,),
        group_names=("مدیریت ۱",),
        allowed_slots=(slot.id,),
        weeks=(1, 2),
        teacher_inactive=inactive,
    )
    room = Room(id=1, code="E-203", kind="normal", capacity=40)
    return Instance(meetings=(meeting,), slots=(slot,), rooms=(room,))


def test_inactive_teacher_is_a_warning_not_a_blocker():
    problems = validate(_instance(inactive=True))
    inactive = [problem for problem in problems if problem.code == "teacher_inactive"]
    assert inactive and inactive[0].severity == WARNING
    assert "غیرفعال" in inactive[0].message
    assert not [problem for problem in problems if problem.severity == "blocking"]


def test_active_teacher_adds_no_warning():
    problems = validate(_instance(inactive=False))
    assert not [problem for problem in problems if problem.code == "teacher_inactive"]
