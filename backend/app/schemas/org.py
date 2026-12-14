import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, computed_field

from app.models.enums import SemesterType
from app.schemas.common import ORMModel
from app.services.teacher_identity import normalise
from app.utils.jalali import from_jalali, to_jalali

SEMESTER_LABELS = {
    1: "نیمسال اول (مهر)",
    2: "نیمسال دوم (بهمن)",
    3: "ترم تابستان",
}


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

    @computed_field
    @property
    def semester_label(self) -> str:
        val = self.semester.value if isinstance(self.semester, SemesterType) else int(self.semester)
        return SEMESTER_LABELS.get(val, f"ترم {val}")


class TermWrite(BaseModel):
    code: str = ""
    year: Optional[int] = None
    semester: Optional[int] = None
    start_date_jalali: str = Field(examples=["1405/07/01"])
    end_date_jalali: str = Field(examples=["1405/10/30"])
    total_weeks: int = 16
    is_active: bool = True

    def to_columns(self) -> dict:
        start = from_jalali(self.start_date_jalali)
        start_year = int(normalise(str(self.start_date_jalali)).replace("-", "/").split("/")[0])
        raw_code = normalise(self.code).strip()

        year = self.year
        sem = self.semester

        if not raw_code and year is not None and sem is not None:
            raw_code = f"{year}{sem}"

        m5 = re.fullmatch(r"(\d{4})([123])", raw_code)
        m_dash = re.fullmatch(r"(\d{4})-([123])", raw_code)
        if m5:
            year = year or int(m5.group(1))
            sem = sem or int(m5.group(2))
        elif m_dash:
            year = year or int(m_dash.group(1))
            sem = sem or int(m_dash.group(2))
        else:
            year = year or start_year
            if sem is None:
                if raw_code.endswith(("1", "-1")):
                    sem = 1
                elif raw_code.endswith(("3", "-3")):
                    sem = 3
                else:
                    sem = 2

        if sem not in (1, 2, 3):
            raise ValueError("شماره نیمسال باید ۱ (مهر)، ۲ (بهمن) یا ۳ (تابستان) باشد.")

        return {
            "code": raw_code or f"{year}{sem}",
            "year": year,
            "semester": SemesterType(sem),
            "start_date": start,
            "end_date": from_jalali(self.end_date_jalali),
            "total_weeks": self.total_weeks,
            "is_active": self.is_active,
        }
