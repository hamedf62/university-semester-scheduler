from typing import Optional

from pydantic import BaseModel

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
    capacity: int
    type: str = "normal"
    is_active: bool = True


class TeacherRead(ORMModel):
    id: int
    name: str
    code: str
    faculty_id: Optional[int] = None
    max_sessions_per_week: int
    is_active: bool


class TeacherWrite(BaseModel):
    name: str
    code: str
    faculty_id: Optional[int] = None
    max_sessions_per_week: int = 20
    is_active: bool = True
