from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, Enum):
    #: مدیر آموزش — مشاهدهٔ برنامهٔ هفتگی (فقط‌خواندنی)
    EDUCATION_ADMIN = "education_admin"
    #: مدیر گروه — انتخاب دروس ارائه‌شده و تکمیل حضور اساتید رشته‌های خود
    DEPARTMENT_HEAD = "department_head"
    #: استاد — ثبت برنامهٔ حضور هفتگی خودش
    TEACHER = "teacher"
    #: کارشناس گروه — گروه‌های ورودی، دروس ترم و اساتید
    DEPARTMENT_EXPERT = "department_expert"
    #: مدیر سامانه (مقدار قدیمی scheduler) — همه‌چیز؛ تنها نقش مجاز به بهینه‌سازی
    SCHEDULER = "scheduler"


class User(SQLModel, table=True):
    __tablename__ = "app_user"

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    display_name: str
    role: Role = Field(default=Role.DEPARTMENT_EXPERT)
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")
    #: گروه آموزشی کارشناس؛ گزارش پیشرفت ورود داده بر همین اساس تفکیک می‌شود.
    department: str = Field(default="", index=True)
    #: اتصال اختیاری کاربر به یک استاد؛ پنل «برنامهٔ حضور من» با همین باز می‌شود.
    teacher_id: Optional[int] = Field(default=None, foreign_key="teacher.id", index=True)
    is_active: bool = Field(default=True)
    #: حساب‌های ساخته‌شده با رمز پیش‌فرض (کد ملی) تا اولین تغییر رمز علامت می‌خورند.
    must_change_password: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow)


class UserProgram(SQLModel, table=True):
    """رشته‌هایی که مدیر گروه/کارشناس به آن‌ها دسترسی دارد."""

    __tablename__ = "user_program"

    user_id: int = Field(foreign_key="app_user.id", primary_key=True)
    program_id: int = Field(foreign_key="program.id", primary_key=True, index=True)


class TermCourse(SQLModel, table=True):
    """درس قابل ارائه در یک ترم (هر ترم = یک پروژه، جدا از ترم‌های دیگر)."""

    __tablename__ = "term_course"

    project_id: int = Field(foreign_key="project.id", primary_key=True)
    course_id: int = Field(foreign_key="course.id", primary_key=True, index=True)
    required_room_type: Optional[str] = Field(default=None, foreign_key="room_kind.code", max_length=64)
    selected_by: Optional[int] = Field(default=None, foreign_key="app_user.id")
    updated_at: datetime = Field(default_factory=utcnow)


class CohortCourse(SQLModel, table=True):
    """دروسی که یک گروه ورودی در یک نیمسال باید اخذ کند.

    `teacher_id` استادِ همان گروه درس است: هیچ گروه درسی بدون استاد ساخته
    نمی‌شود. یک درس می‌تواند برای گروه‌های مختلف استادان متفاوت داشته باشد.
    """

    __tablename__ = "cohort_course"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    group_id: int = Field(foreign_key="studentgroup.id", index=True)
    course_id: int = Field(foreign_key="course.id", index=True)
    teacher_id: Optional[int] = Field(default=None, foreign_key="teacher.id", index=True)
    population: int = Field(ge=1)
