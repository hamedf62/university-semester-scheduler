from typing import List, Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class CourseRead(ORMModel):
    id: int
    code: str
    name: str
    units: int
    units_practical: int
    required_room_type: str
    min_population: int
    max_population: int
    department: str = ""
    department_code: str = ""
    degree_level: str = ""
    course_type: str = ""
    course_mode: str = "عادی"
    is_active: bool = True
    is_schedulable: bool = True
    faculty_id: Optional[int] = None


class CourseWrite(BaseModel):
    code: str
    name: str
    units: int = 3
    units_practical: int = 0
    required_room_type: str = "normal"
    min_population: int = 5
    max_population: int = 80
    department: str = ""
    department_code: str = ""
    degree_level: str = ""
    course_type: str = ""
    course_mode: str = "عادی"
    is_active: bool = True
    is_schedulable: bool = True
    faculty_id: Optional[int] = None


class GroupRead(ORMModel):
    id: int
    name: str
    code: str
    program_id: int
    entry_year: int
    entry_semester: int
    current_semester: int
    population: int
    allowed_days: Optional[str] = None


class GroupWrite(BaseModel):
    name: str
    code: str
    program_id: int
    entry_year: int
    entry_semester: int = 1
    current_semester: int = 1
    population: int
    allowed_days: Optional[str] = None


class SectionRead(ORMModel):
    id: int
    project_id: int
    course_id: int
    teacher_id: Optional[int] = None
    code: str
    population: int
    meetings_override: Optional[int] = None
    required_room_type: Optional[str] = None
    week_parity: str
    notes: str
    group_ids: List[int] = []


class SectionWrite(BaseModel):
    course_id: int
    #: استاد این گروه درس الزامی است؛ گروه درس بدون استاد ساخته نمی‌شود.
    teacher_id: int
    code: str = "01"
    population: int
    meetings_override: Optional[int] = None
    required_room_type: Optional[str] = None
    week_parity: str = "both"
    notes: str = ""
    group_ids: List[int] = []
