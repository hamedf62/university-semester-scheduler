from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ClassroomRead(ORMModel):
    id: int
    name: str
    code: str
    building: str
    faculty_id: Optional[int] = None
    capacity: int
    type: str
    is_active: bool


class ClassroomWrite(BaseModel):
    name: str
    code: str
    building: str = ""
    faculty_id: Optional[int] = None
    capacity: int = Field(ge=1)
    type: str = "normal"
    is_active: bool = True


class TeacherRead(ORMModel):
    id: int
    first_name: str
    last_name: str
    name: str
    code: Optional[str] = None
    national_code: Optional[str] = None
    department: str = ""
    faculty_id: Optional[int] = None
    rank: Optional[str] = None
    employment: Optional[str] = None
    email: Optional[str] = None
    mobile: Optional[str] = None
    max_sessions_per_week: int
    is_active: bool


class TeacherWrite(BaseModel):
    """ورودی استاد. `name` فقط برای سازگاری/ورود سریع است؛ اگر نام و نام
    خانوادگی جدا نیاید، از همان شکسته می‌شود. اعتبارسنجی نهایی در سرویس
    `teacher_identity` انجام می‌شود تا پیام‌های فارسی یکسان بمانند."""

    first_name: str = ""
    last_name: str = ""
    name: Optional[str] = None
    code: Optional[str] = None
    national_code: Optional[str] = None
    department: Optional[str] = None
    faculty_id: Optional[int] = None
    #: اطلاعات تکمیلی گزارش ۱۱۳۱ گلستان؛ برای ورود دستی هم اختیاری‌اند.
    rank: Optional[str] = None
    employment: Optional[str] = None
    email: Optional[str] = None
    mobile: Optional[str] = None
    max_sessions_per_week: int = 20
    is_active: bool = True


class TeacherOverview(TeacherRead):
    """استاد همراه قابلیت‌های تدریس — فهرست مدیریت اساتید یک‌جا خوانده می‌شود."""

    course_ids: list[int] = []
    temporary_code: bool = False
    sections: int = 0
    terms: int = 0
    availability_windows: int = 0


class ProjectTeacherRead(TeacherRead):
    windows: int = 0
    sections: int = 0
    max_sessions_override: Optional[int] = None


class ProjectTeacherBulk(BaseModel):
    teacher_ids: list[int]
    max_sessions_per_week: Optional[int] = None