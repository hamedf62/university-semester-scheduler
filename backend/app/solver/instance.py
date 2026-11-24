"""ورودی خالص حل‌کننده. هیچ وابستگی‌ای به دیتابیس یا وب ندارد."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Slot:
    id: int
    day: int  # 0=شنبه ... 6=جمعه
    ordinal: int
    weight: int = 4  # واحد نیم‌ساعت


@dataclass(frozen=True)
class Room:
    id: int
    code: str
    kind: str
    capacity: int
    unavailable_slots: frozenset = frozenset()


@dataclass(frozen=True)
class Meeting:
    """یک جلسهٔ ۲ ساعته."""

    key: str
    section_id: int
    meeting_index: int
    course_id: int
    course_name: str
    section_code: str
    teacher_id: int | None
    teacher_name: str
    room_kind: str
    population: int
    group_ids: tuple
    group_names: tuple
    allowed_slots: tuple
    weeks: tuple
    degree: str = "bachelor"


@dataclass(frozen=True)
class Instance:
    meetings: tuple
    slots: tuple
    rooms: tuple
    teacher_max_sessions: dict = field(default_factory=dict)
    group_population: dict = field(default_factory=dict)
    max_sessions_per_day_per_section: int = 1
    noon_ordinal: int = 2

    def slots_in_day(self, day):
        return [s for s in self.slots if s.day == day]

    def slot_by_id(self, sid):
        for s in self.slots:
            if s.id == sid:
                return s
        raise KeyError(sid)

    def meetings_of_section(self, sid):
        return [m for m in self.meetings if m.section_id == sid]

    @property
    def days(self):
        return sorted({s.day for s in self.slots})

    @property
    def weeks(self):
        return (0, 1)
