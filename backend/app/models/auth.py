from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, Enum):
    #: مدیر آموزش — تعریف کلاس‌های فیزیکی هر دانشکده
    EDUCATION_ADMIN = "education_admin"
    #: کارشناس گروه — گروه‌های ورودی، دروس ترم و اساتید
    DEPARTMENT_EXPERT = "department_expert"
    #: مسئول برنامه‌ریزی — اجرای حل و مشاهدهٔ همه‌چیز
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
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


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
