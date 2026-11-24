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
    student_gap_units: int = 0
    room_waste_seats: int = 0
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
            "student_gap_hours": round(self.student_gap_units / 2, 2),
            "room_waste_seats": self.room_waste_seats,
            "sessions_by_ordinal": self.sessions_by_ordinal,
        }


def compute_metrics(instance, placements):
    slots = {s.id: s for s in instance.slots}
    meetings = {m.key: m for m in instance.meetings}
    metrics = Metrics(total_sessions=len(instance.meetings), scheduled_sessions=len(placements))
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
    for (gid, day, _week), ordinals in group_presence.items():
        group_days.setdefault(gid, set()).add(day)
        if len(ordinals) < 2:
            continue
        low, high = min(ordinals), max(ordinals)
        metrics.student_gap_units += instance.group_population.get(gid, 1) * sum(
            s.weight
            for s in instance.slots
            if s.day == day and low <= s.ordinal <= high and s.ordinal not in ordinals
        )

    for gid, days in group_days.items():
        metrics.student_presence_days += instance.group_population.get(gid, 1) * len(days)
        metrics.per_group[gid] = {"presence_days": len(days)}

    for key in placements:
        meeting = meetings[key]
        candidates = [
            r for r in instance.rooms if r.kind == meeting.room_kind and r.capacity >= meeting.population
        ]
        if candidates:
            metrics.room_waste_seats += min(r.capacity - meeting.population for r in candidates)
    return metrics
