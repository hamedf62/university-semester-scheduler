from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Teacher(SQLModel, table=True):
    """استاد — موجودیت سراسری سامانه، مستقل از ترم.

    هویت استاد با «شمارهٔ استادی» گلستان یا «کد ملی» شناخته می‌شود؛ دست‌کم
    یکی از این دو الزامی است و هر دو باید یکتا باشند. تخصیص استاد به ترم در
    `ProjectTeacher` و ساعات حضور در `TeacherAvailability` نگه داشته می‌شود.
    """

    __tablename__ = "teacher"

    id: Optional[int] = Field(default=None, primary_key=True)
    first_name: str = Field(default="", index=True)
    last_name: str = Field(default="", index=True)
    #: نام کاملِ مشتق‌شده؛ گزارش‌ها و جست‌وجو از این ستون می‌خوانند.
    name: str = Field(default="", index=True)
    #: شمارهٔ استادی در گلستان — یکتا و اختیاری (اگر کد ملی درج شود).
    code: Optional[str] = Field(default=None, index=True, unique=True)
    #: کد ملی ده‌رقمی — یکتا و اختیاری (اگر شمارهٔ استادی درج شود).
    national_code: Optional[str] = Field(default=None, index=True, unique=True)
    #: گروه آموزشی در گلستان — برای فیلتر و تخصیص درس به کار می‌رود.
    department: str = Field(default="", index=True)
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")
    #: اطلاعات تماس/استخدام از گزارش ۱۱۳۱. فقط با همگام‌سازی گلستان پر می‌شوند
    #: و مانند `department` اختیاری‌اند؛ رکورد دستی موجود از دست نمی‌رود.
    rank: Optional[str] = Field(default=None)
    employment: Optional[str] = Field(default=None)
    email: Optional[str] = Field(default=None)
    mobile: Optional[str] = Field(default=None)
    max_sessions_per_week: int = Field(default=20, ge=1, le=40)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class TeacherCourse(SQLModel, table=True):
    """دروس قابل تدریس استاد **در یک ترم مشخص**.

    کارشناس گروه ابتدای هر ترم اعلام می‌کند هر استاد کدام درس‌ها را می‌تواند
    ارائه دهد (`project_id`). رابطه چند‌به‌چند است: یک استاد چند درس و یک درس
    چند استاد. برای ترم بعد، فهرست ترم قبل قابل کپی است.
    """

    __tablename__ = "teacher_course"

    project_id: int = Field(foreign_key="project.id", primary_key=True)
    teacher_id: int = Field(foreign_key="teacher.id", primary_key=True, index=True)
    course_id: int = Field(foreign_key="course.id", primary_key=True, index=True)


class ProjectTeacher(SQLModel, table=True):
    """حضور استاد در یک ترم (پروژه).

    فهرست اساتیدِ قابل انتخاب در آن ترم است؛ برنامه‌ریزی فقط از این فهرست
    استاد برمی‌دارد. `max_sessions_per_week` اگر پر شود، سقف سراسری استاد را
    برای همین ترم بازنویسی می‌کند.
    """

    __tablename__ = "project_teacher"

    project_id: int = Field(foreign_key="project.id", primary_key=True)
    teacher_id: int = Field(foreign_key="teacher.id", primary_key=True)
    max_sessions_per_week: Optional[int] = Field(default=None, ge=1, le=40)
    note: str = Field(default="")


class TeacherAvailability(SQLModel, table=True):
    """پنجرهٔ حضور استاد در یک پروژه."""

    __tablename__ = "teacher_availability"

    id: Optional[int] = Field(default=None, primary_key=True)
    teacher_id: int = Field(foreign_key="teacher.id", index=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    day_of_week: int = Field(ge=0, le=6)
    start_ordinal: int = Field(ge=0)
    end_ordinal: int = Field(ge=0)