from datetime import date, datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.enums import Degree, SemesterType


def utcnow() -> datetime:
    """SQLModel 0.0.50+ فقط datetime آگاه به timezone را می‌پذیرد."""
    return datetime.now(timezone.utc)


class Faculty(SQLModel, table=True):
    __tablename__ = "faculty"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True, unique=True)


class Program(SQLModel, table=True):
    """رشتهٔ تحصیلی."""

    __tablename__ = "program"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True)
    faculty_id: int = Field(foreign_key="faculty.id", index=True)
    degree: Degree = Field(default=Degree.BACHELOR)
    duration_semesters: int = Field(default=8, ge=2, le=12)


class Term(SQLModel, table=True):
    """نیمسال تحصیلی. تاریخ‌ها میلادی ذخیره می‌شوند؛ API شمسی می‌دهد."""

    __tablename__ = "term"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    year: int
    semester: SemesterType = Field(default=SemesterType.FIRST)
    start_date: date
    end_date: date
    total_weeks: int = Field(default=16, ge=1, le=30)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class TermHoliday(SQLModel, table=True):
    __tablename__ = "term_holiday"

    id: Optional[int] = Field(default=None, primary_key=True)
    term_id: int = Field(foreign_key="term.id", index=True)
    holiday_date: date
    title: str = Field(default="")
