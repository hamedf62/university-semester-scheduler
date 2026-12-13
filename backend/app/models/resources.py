from typing import Optional

from sqlmodel import Field, SQLModel




class RoomKind(SQLModel, table=True):
    __tablename__ = "room_kind"

    code: str = Field(primary_key=True, max_length=64)
    label: str = Field(max_length=100)
    is_active: bool = True


class Classroom(SQLModel, table=True):
    __tablename__ = "classroom"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True, unique=True)
    building: str = Field(default="")
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id", index=True)
    capacity: int = Field(ge=1)
    type: str = Field(default="normal", max_length=64, foreign_key="room_kind.code")
    is_active: bool = Field(default=True)


class ProjectRoomState(SQLModel, table=True):
    """وضعیت یک کلاس در یک ترم.

    کلاس‌ها سراسری و مشترک بین ترم‌ها هستند؛ اگر برای ترمی ردیف `is_active=False`
    ثبت شود، آن کلاس در برنامه‌ریزی همان ترم استفاده نمی‌شود (تعمیر، تغییر کاربری…).
    """

    __tablename__ = "project_room"

    project_id: int = Field(foreign_key="project.id", primary_key=True)
    classroom_id: int = Field(foreign_key="classroom.id", primary_key=True)
    is_active: bool = Field(default=True)
    note: str = Field(default="")


class ClassroomUnavailability(SQLModel, table=True):
    __tablename__ = "classroom_unavailability"

    id: Optional[int] = Field(default=None, primary_key=True)
    classroom_id: int = Field(foreign_key="classroom.id", index=True)
    timeslot_id: int = Field(foreign_key="timeslot.id", index=True)
    reason: str = Field(default="")


class TimeSlot(SQLModel, table=True):
    """بازهٔ زمانی. ordinal ترتیب در روز است و پایهٔ محاسبهٔ شکاف."""

    __tablename__ = "timeslot"

    id: Optional[int] = Field(default=None, primary_key=True)
    day_of_week: int = Field(ge=0, le=6)  # 0=شنبه ... 6=جمعه
    ordinal: int = Field(ge=0)
    start_time: str
    end_time: str
    weight: int = Field(default=4, ge=1, le=8)
