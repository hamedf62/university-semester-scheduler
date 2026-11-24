from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Teacher(SQLModel, table=True):
    __tablename__ = "teacher"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True, unique=True)
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")
    max_sessions_per_week: int = Field(default=20, ge=1, le=40)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class TeacherCourse(SQLModel, table=True):
    """قابلیت تدریس: استاد فقط این درس‌ها را می‌تواند ارائه دهد."""

    __tablename__ = "teacher_course"

    teacher_id: int = Field(foreign_key="teacher.id", primary_key=True)
    course_id: int = Field(foreign_key="course.id", primary_key=True)


class TeacherAvailability(SQLModel, table=True):
    """پنجرهٔ حضور استاد در یک پروژه."""

    __tablename__ = "teacher_availability"

    id: Optional[int] = Field(default=None, primary_key=True)
    teacher_id: int = Field(foreign_key="teacher.id", index=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    day_of_week: int = Field(ge=0, le=6)
    start_ordinal: int = Field(ge=0)
    end_ordinal: int = Field(ge=0)
