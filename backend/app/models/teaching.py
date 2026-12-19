from typing import List, Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from app.models.enums import WeekParity


class Course(SQLModel, table=True):
    __tablename__ = "course"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str = Field(index=True)
    #: واحد درس — تنها منبع تعیین تعداد جلسات (هر واحد = یک جلسهٔ ۲ ساعته
    #: در چرخهٔ دو هفته‌ای).
    units: int = Field(default=3, ge=0, le=24)
    units_practical: int = Field(default=0, ge=0, le=24)
    required_room_type: str = Field(default="normal", max_length=64, foreign_key="room_kind.code")
    min_population: int = Field(default=5, ge=1)
    max_population: int = Field(default=80, ge=1)
    #: گروه آموزشیِ ارائه‌دهنده (مدیریت، حسابداری، ...). در فایل گلستان ستون
    #: «گروه آموزشي درس» است و محور اصلی فیلتر و نمای هفتگی گروه‌ها.
    department: str = Field(default="", index=True)
    department_code: str = Field(default="", index=True)
    #: مقطع درس (کارشناسی، کارشناسی ناپیوسته، کاردانی، تحصیلات تکمیلی، دکتری).
    degree_level: str = Field(default="", index=True)
    #: نوع درس (پایه، اصلی، تخصصی، اختیاری، جبرانی، عمومی، مهارتی).
    course_type: str = Field(default="")
    #: حالت درس (عادی، پایان‌نامه، رساله، کارآموزی، پروژه).
    course_mode: str = Field(default="عادی")
    is_active: bool = Field(default=True, index=True)
    is_schedulable: bool = Field(default=True)
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id")


class CurriculumEntry(SQLModel, table=True):
    __tablename__ = "curriculum"

    id: Optional[int] = Field(default=None, primary_key=True)
    program_id: int = Field(foreign_key="program.id", index=True)
    course_id: int = Field(foreign_key="course.id", index=True)
    semester_no: int = Field(ge=1, le=12)
    is_required: bool = Field(default=True)


class StudentGroup(SQLModel, table=True):
    """گروه دانشجویی (ورودی یک رشته)."""

    __tablename__ = "studentgroup"
    __table_args__ = (
        UniqueConstraint("program_id", "code", name="uq_studentgroup_program_code"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    code: str = Field(index=True)
    program_id: int = Field(foreign_key="program.id", index=True)
    entry_year: int
    entry_semester: int = Field(default=1, ge=1, le=2)
    current_semester: int = Field(default=1, ge=1, le=12)
    population: int = Field(ge=1)
    allowed_days: Optional[str] = Field(default=None)


class ProjectCohort(SQLModel, table=True):
    """تعداد دانشجویان یک گروه ورودی در یک ترم (پروژه).

    `StudentGroup.population` عدد سراسری/پیش‌فرض است؛ اگر برای ترم ردیفی ثبت
    شود، همان ملاک برنامه‌ریزی و ظرفیت کلاس است.
    """

    __tablename__ = "project_cohort"

    project_id: int = Field(foreign_key="project.id", primary_key=True)
    group_id: int = Field(foreign_key="studentgroup.id", primary_key=True)
    population: int = Field(ge=1, le=2000)
    note: str = Field(default="")


class Section(SQLModel, table=True):
    """گروه درسی: یک ارائه از یک درس در یک نیمسال."""

    __tablename__ = "section"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    course_id: int = Field(foreign_key="course.id", index=True)
    teacher_id: Optional[int] = Field(default=None, foreign_key="teacher.id", index=True)
    code: str = Field(default="01")
    population: int = Field(ge=1)
    meetings_override: Optional[int] = Field(default=None, ge=1, le=6)
    required_room_type: Optional[str] = Field(default=None, max_length=64, foreign_key="room_kind.code")
    week_parity: WeekParity = Field(default=WeekParity.BOTH)
    #: درسی که جلسهٔ هفتگی ندارد (پایان‌نامه، کارآموزی) در برنامه‌ریزی زمان/مکان نمی‌گیرد.
    is_schedulable: bool = Field(default=True)
    notes: str = Field(default="")
    groups: List["SectionGroup"] = Relationship()


class SectionGroup(SQLModel, table=True):
    __tablename__ = "section_group"

    section_id: int = Field(foreign_key="section.id", primary_key=True)
    group_id: int = Field(foreign_key="studentgroup.id", primary_key=True)
    #: شمارهٔ زیرگروه در تقسیم ورودی پرجمعیت (۰ = کل ورودی، ۱..k = زیرگروه)
    subgroup_index: int = Field(default=0, ge=0)
    subgroup_count: int = Field(default=1, ge=1)
