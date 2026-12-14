"""ورودی خالص حل‌کننده. هیچ وابستگی‌ای به دیتابیس یا وب ندارد."""

from dataclasses import dataclass, field
from functools import cached_property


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
    #: استاد برای این درس در فهرست «دروس قابل تدریس» ثبت شده است.
    teacher_qualified: bool = True
    #: برای استاد در همین ترم ساعت حضور ثبت شده است.
    teacher_has_windows: bool = True
    #: استاد در سامانه غیرفعال شده است (مثلاً در آخرین دریافت گلستان نیامده).
    teacher_inactive: bool = False


@dataclass(frozen=True)
class Instance:
    meetings: tuple
    slots: tuple
    rooms: tuple
    teacher_max_sessions: dict = field(default_factory=dict)
    group_population: dict = field(default_factory=dict)
    max_sessions_per_day_per_section: int = 1
    noon_ordinal: int = 2

    # ── ایندکس‌های مشتق‌شده ─────────────────────────────────────────────
    # روی دادهٔ واقعی (۱٬۴۱۱ جلسه، ۲۸۹ استاد) پیمایش کامل `meetings` در هر
    # (استاد × بازه × هفته) حدود ۳۰ میلیون گام می‌شد و ساخت سطح دوم را از
    # بودجهٔ زمانی بیرون می‌انداخت. این ایندکس‌ها یک بار ساخته می‌شوند و
    # مدل/اهداف از آن‌ها می‌خوانند.
    @cached_property
    def slots_by_id(self) -> dict:
        return {slot.id: slot for slot in self.slots}

    @cached_property
    def slots_by_day(self) -> dict:
        out: dict[int, list] = {}
        for slot in self.slots:
            out.setdefault(slot.day, []).append(slot)
        for values in out.values():
            values.sort(key=lambda s: s.ordinal)
        return out

    @cached_property
    def meetings_by_section(self) -> dict:
        out: dict[int, list] = {}
        for meeting in self.meetings:
            out.setdefault(meeting.section_id, []).append(meeting)
        for values in out.values():
            values.sort(key=lambda m: m.meeting_index)
        return out

    @cached_property
    def meetings_by_teacher(self) -> dict:
        out: dict[int | None, list] = {}
        for meeting in self.meetings:
            out.setdefault(meeting.teacher_id, []).append(meeting)
        return out

    @cached_property
    def meetings_by_group(self) -> dict:
        out: dict[int, list] = {}
        for meeting in self.meetings:
            for group_id in meeting.group_ids:
                out.setdefault(group_id, []).append(meeting)
        return out

    @cached_property
    def meetings_by_kind(self) -> dict:
        out: dict[str, list] = {}
        for meeting in self.meetings:
            out.setdefault(meeting.room_kind, []).append(meeting)
        return out

    def slots_in_day(self, day):
        return self.slots_by_day.get(day, [])

    def slot_by_id(self, sid):
        return self.slots_by_id[sid]

    def meetings_of_section(self, sid):
        return self.meetings_by_section.get(sid, [])

    @property
    def days(self):
        return sorted({s.day for s in self.slots})

    @property
    def weeks(self):
        return (0, 1)