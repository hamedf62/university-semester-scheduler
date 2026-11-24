from datetime import date

from pydantic import BaseModel, Field, computed_field

from app.schemas.common import ORMModel
from app.utils.jalali import from_jalali, to_jalali


class FacultyRead(ORMModel):
    id: int
    name: str
    code: str


class FacultyWrite(BaseModel):
    name: str
    code: str


class ProgramRead(ORMModel):
    id: int
    name: str
    code: str
    faculty_id: int
    degree: str
    duration_semesters: int


class ProgramWrite(BaseModel):
    name: str
    code: str
    faculty_id: int
    degree: str = "bachelor"
    duration_semesters: int = 8


class TermRead(ORMModel):
    id: int
    code: str
    year: int
    semester: int
    start_date: date
    end_date: date
    total_weeks: int
    is_active: bool

    @computed_field
    @property
    def start_date_jalali(self) -> str:
        return to_jalali(self.start_date)

    @computed_field
    @property
    def end_date_jalali(self) -> str:
        return to_jalali(self.end_date)


class TermWrite(BaseModel):
    code: str
    start_date_jalali: str = Field(examples=["1404/07/01"])
    end_date_jalali: str = Field(examples=["1405/02/31"])
    total_weeks: int = 16
    is_active: bool = True

    def to_columns(self) -> dict:
        start = from_jalali(self.start_date_jalali)
        year = int(str(self.start_date_jalali).replace("-", "/").split("/")[0])
        return {
            "code": self.code,
            "year": year,
            "semester": 1 if self.code.endswith("-1") else 2,
            "start_date": start,
            "end_date": from_jalali(self.end_date_jalali),
            "total_weeks": self.total_weeks,
            "is_active": self.is_active,
        }
