"""سنجه‌های مستقل از مدل — تا اشکال مدل را لو بدهند."""

from dataclasses import dataclass, field


@dataclass
class Metrics:
    total_sessions: int = 0
    scheduled_sessions: int = 0
    unassigned_sessions: int = 0
    teacher_gap_units: int = 0
    teacher_presence_days: int = 0
    student_presence_days: int = 0
    student_day_gaps: int = 0
    student_gap_units: int = 0
    room_waste_seats: int = 0
    allocated_seat_weeks: int = 0
    used_seat_weeks: int = 0
    weeks: int = 1
    sessions_by_ordinal: dict = field(default_factory=dict)
    per_teacher: dict = field(default_factory=dict)
    per_group: dict = field(default_factory=dict)

    def as_dict(self):
        return {
            "total_sessions": self.total_sessions,
            "scheduled_sessions": self.scheduled_sessions,
            "unassigned_sessions": self.unassigned_sessions,
            "teacher_gap_hours": round(self.teacher_gap_units / 2, 2),
            "teacher_presence_days": self.teacher_presence_days,
            "student_presence_days": self.student_presence_days,
            "student_day_gaps": self.student_day_gaps,
            "student_gap_hours": round(self.student_gap_units / 2, 2),
            "room_waste_seats": self.room_waste_seats,
            "used_seat_weeks": self.used_seat_weeks,
            "allocated_seat_weeks": self.allocated_seat_weeks,
            "empty_seat_weeks": self.allocated_seat_weeks - self.used_seat_weeks,
            "room_fill_pct": (round(100 * self.used_seat_weeks / self.allocated_seat_weeks, 2)
                              if self.allocated_seat_weeks else None),
            "weeks": self.weeks,
            "sessions_by_ordinal": self.sessions_by_ordinal,
            "per_group": self.per_group,
        }


def normalise_goal_values(goals: list[dict], weeks: int) -> list[dict]:
    """مقدار هدف‌های «وقفه» از واحدِ هر هفته به ساعتِ یک هفته تبدیل می‌شود تا
    با سنجه‌ها (که تقسیم بر تعداد هفته‌های چرخه شده‌اند) هم‌خوان باشد."""
    divisor = max(1, int(weeks or 1))
    for goal in goals:
        if goal.get("name") in ("teacher_gap", "student_gap") and goal.get("value") is not None:
            goal["value"] = round(goal["value"] / divisor, 2)
    return goals


def compute_metrics(instance, placements, room_assignments=None):
    slots = {s.id: s for s in instance.slots}
    meetings = {m.key: m for m in instance.meetings}
    rooms = {r.id: r for r in instance.rooms}
    metrics = Metrics(total_sessions=len(instance.meetings), scheduled_sessions=len(placements))
    metrics.weeks = len(getattr(instance, "weeks", (0, 1)))
    metrics.unassigned_sessions = metrics.total_sessions - metrics.scheduled_sessions

    teacher_presence = {}
    for key, slot_id in placements.items():
        meeting = meetings[key]
        slot = slots[slot_id]
        metrics.sessions_by_ordinal[slot.ordinal] = metrics.sessions_by_ordinal.get(slot.ordinal, 0) + 1
        if meeting.teacher_id is None:
            continue
        for week in meeting.weeks:
            teacher_presence.setdefault((meeting.teacher_id, slot.day, week), set()).add(slot.ordinal)

    for (teacher_id, day, _week), ordinals in teacher_presence.items():
        low, high = min(ordinals), max(ordinals)
        metrics.teacher_gap_units += sum(
            s.weight
            for s in instance.slots
            if s.day == day and low <= s.ordinal <= high and s.ordinal not in ordinals
        )

    teacher_days = {}
    for (teacher_id, day, _week), ordinals in teacher_presence.items():
        if ordinals:
            teacher_days.setdefault(teacher_id, set()).add(day)
    metrics.teacher_presence_days = sum(len(v) for v in teacher_days.values())
    for teacher_id, days in teacher_days.items():
        metrics.per_teacher[teacher_id] = {"presence_days": len(days)}

    group_presence = {}
    for key, slot_id in placements.items():
        meeting = meetings[key]
        slot = slots[slot_id]
        for gid in meeting.group_ids:
            for week in meeting.weeks:
                group_presence.setdefault((gid, slot.day, week), set()).add(slot.ordinal)

    group_days = {}
    group_gap_units: dict[int, int] = {}
    for (gid, day, _week), ordinals in group_presence.items():
        group_days.setdefault(gid, set()).add(day)
        if len(ordinals) < 2:
            continue
        low, high = min(ordinals), max(ordinals)
        gap_u = sum(
            s.weight
            for s in instance.slots
            if s.day == day and low <= s.ordinal <= high and s.ordinal not in ordinals
        )
        group_gap_units[gid] = group_gap_units.get(gid, 0) + gap_u
        metrics.student_gap_units += instance.group_population.get(gid, 1) * gap_u

    ordered_days = sorted({s.day for s in instance.slots})
    for gid, days in group_days.items():
        pop = instance.group_population.get(gid, 1)
        metrics.student_presence_days += pop * len(days)
        gap_days = (
            sum(1 for d in ordered_days if min(days) < d < max(days) and d not in days)
            if len(days) >= 2
            else 0
        )
        metrics.student_day_gaps += pop * gap_days
        metrics.per_group[gid] = {
            "presence_days": len(days),
            "day_gaps": gap_days,
            "gap_hours": round(group_gap_units.get(gid, 0) / 2, 2),
            "active_days": sorted(days),
            "population": pop,
        }

    # دورریز صندلی فقط از کلاسِ واقعاً تخصیص‌یافته محاسبه می‌شود؛ اگر نگاشت
    # اتاق‌ها داده نشده باشد، صفر می‌ماند تا عدد گمراه‌کننده ساخته نشود.
    # `assign_rooms` فهرستی از RoomAssignment می‌دهد، ولی این تابع با نگاشت
    # سادهٔ key→room_id هم کار می‌کند (تست‌ها و گزارش‌های سبک‌تر).
    pairs = (
        [(a.meeting_key, a.room_id) for a in room_assignments]
        if isinstance(room_assignments, (list, tuple))
        else list((room_assignments or {}).items())
    )
    for key, room_id in pairs:
        meeting = meetings.get(key)
        room = rooms.get(room_id)
        if meeting is None or room is None:
            continue
        metrics.room_waste_seats += max(0, room.capacity - meeting.population)
        metrics.allocated_seat_weeks += len(meeting.weeks) * room.capacity
        metrics.used_seat_weeks += len(meeting.weeks) * meeting.population
    return metrics
