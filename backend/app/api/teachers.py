from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.api.crud import build_crud_router
from app.db import get_session
from app.models import Teacher, TeacherAvailability, TeacherCourse
from app.schemas.catalog import TeacherRead, TeacherWrite
from app.services.availability_parser import parse_availability

router = build_crud_router(
    model=Teacher,
    read_model=TeacherRead,
    write_model=TeacherWrite,
    prefix="/teachers",
    tag="Teachers",
    search_fields=("name", "code"),
)


class AvailabilityWindow(BaseModel):
    day_of_week: int
    start_ordinal: int
    end_ordinal: int


@router.get("/{teacher_id}/availability", response_model=List[AvailabilityWindow])
async def get_availability(
    teacher_id: int, project_id: int, session: AsyncSession = Depends(get_session)
):
    stmt = select(TeacherAvailability).where(
        TeacherAvailability.teacher_id == teacher_id,
        TeacherAvailability.project_id == project_id,
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        AvailabilityWindow(
            day_of_week=row.day_of_week,
            start_ordinal=row.start_ordinal,
            end_ordinal=row.end_ordinal,
        )
        for row in rows
    ]


@router.put("/{teacher_id}/availability", status_code=204)
async def replace_availability(
    teacher_id: int,
    project_id: int,
    windows: List[AvailabilityWindow],
    session: AsyncSession = Depends(get_session),
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "teacher not found")
    await set_windows(session, teacher_id, project_id, windows)


async def set_windows(session, teacher_id: int, project_id: int, windows) -> None:
    await session.execute(
        delete(TeacherAvailability).where(
            TeacherAvailability.teacher_id == teacher_id,
            TeacherAvailability.project_id == project_id,
        )
    )
    for window in windows:
        start = window.start_ordinal if hasattr(window, "start_ordinal") else window["start_ordinal"]
        end = window.end_ordinal if hasattr(window, "end_ordinal") else window["end_ordinal"]
        day = window.day_of_week if hasattr(window, "day_of_week") else window["day_of_week"]
        if end < start:
            raise HTTPException(422, "end_ordinal must be >= start_ordinal")
        session.add(
            TeacherAvailability(
                teacher_id=teacher_id,
                project_id=project_id,
                day_of_week=day,
                start_ordinal=start,
                end_ordinal=end,
            )
        )
    await session.commit()


@router.get("/{teacher_id}/courses", response_model=List[int])
async def get_teacher_courses(teacher_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(TeacherCourse.course_id).where(TeacherCourse.teacher_id == teacher_id)
    return list((await session.execute(stmt)).scalars().all())


@router.put("/{teacher_id}/courses", status_code=204)
async def replace_teacher_courses(
    teacher_id: int, course_ids: List[int], session: AsyncSession = Depends(get_session)
):
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(404, "teacher not found")
    await session.execute(delete(TeacherCourse).where(TeacherCourse.teacher_id == teacher_id))
    for course_id in course_ids:
        session.add(TeacherCourse(teacher_id=teacher_id, course_id=course_id))
    await session.commit()


class TeacherQuickCreate(BaseModel):
    name: str
    faculty_id: Optional[int] = None


@router.post("/quick", response_model=TeacherRead, status_code=201)
async def quick_create_teacher(
    payload: TeacherQuickCreate, session: AsyncSession = Depends(get_session)
):
    name = " ".join(payload.name.split())
    if len(name) < 3:
        raise HTTPException(422, "نام کامل استاد الزامی است")
    existing = (
        await session.execute(select(Teacher).where(Teacher.name == name))
    ).scalars().first()
    if existing:
        return TeacherRead.model_validate(existing)
    count = (await session.execute(select(Teacher))).scalars().all()
    teacher = Teacher(
        name=name, code=f"T{len(count) + 1:04d}", faculty_id=payload.faculty_id
    )
    session.add(teacher)
    await session.commit()
    await session.refresh(teacher)
    return TeacherRead.model_validate(teacher)


class AvailabilityParseRequest(BaseModel):
    text: str


@router.post("/{teacher_id}/availability:parse")
async def parse_and_store_availability(
    teacher_id: int,
    project_id: int,
    payload: AvailabilityParseRequest,
    session: AsyncSession = Depends(get_session),
):
    windows = parse_availability(payload.text)
    if not windows:
        raise HTTPException(422, "هیچ پنجرهٔ معتبری پیدا نشد. مثال: یکشنبه‌ها ۱۲ تا ۲۰")
    await set_windows(session, teacher_id, project_id, windows)
    return windows
