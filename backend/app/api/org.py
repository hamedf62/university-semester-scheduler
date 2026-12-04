from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.crud import build_crud_router
from app.db import get_session
from app.models import Faculty, Program, Term, TermHoliday
from app.models.auth import Role
from app.schemas.org import (
    FacultyRead,
    FacultyWrite,
    ProgramRead,
    ProgramWrite,
    TermRead,
    TermWrite,
)
from app.services.auth import require_role
from app.utils.jalali import from_jalali, to_jalali

faculty_router = build_crud_router(
    model=Faculty,
    read_model=FacultyRead,
    write_model=FacultyWrite,
    prefix="/faculties",
    tag="Faculties",
    search_fields=("name", "code"),
    write_roles=(Role.SCHEDULER, Role.EDUCATION_ADMIN),
)
program_router = build_crud_router(
    model=Program,
    read_model=ProgramRead,
    write_model=ProgramWrite,
    prefix="/programs",
    tag="Programs",
    search_fields=("name", "code"),
    write_roles=(Role.SCHEDULER, Role.EDUCATION_ADMIN),
)

term_router = APIRouter(prefix="/terms", tags=["Terms"])
_term_writer = require_role(Role.SCHEDULER, Role.EDUCATION_ADMIN)


@term_router.get("")
async def list_terms(session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Term).order_by(Term.id))).scalars().all()
    return [TermRead.model_validate(row).model_dump() for row in rows]


@term_router.post("", status_code=201, dependencies=[Depends(_term_writer)])
async def create_term(payload: TermWrite, session: AsyncSession = Depends(get_session)):
    row = Term(**payload.to_columns())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return TermRead.model_validate(row).model_dump()


@term_router.put("/{term_id}", dependencies=[Depends(_term_writer)])
async def update_term(
    term_id: int, payload: TermWrite, session: AsyncSession = Depends(get_session)
):
    row = await session.get(Term, term_id)
    if row is None:
        raise HTTPException(404, "term not found")
    for field, value in payload.to_columns().items():
        setattr(row, field, value)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return TermRead.model_validate(row).model_dump()


@term_router.get("/{term_id}/holidays")
async def list_holidays(term_id: int, session: AsyncSession = Depends(get_session)):
    stmt = (
        select(TermHoliday)
        .where(TermHoliday.term_id == term_id)
        .order_by(TermHoliday.holiday_date)
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {"id": r.id, "title": r.title, "date_jalali": to_jalali(r.holiday_date)} for r in rows
    ]


@term_router.post("/{term_id}/holidays", status_code=201, dependencies=[Depends(_term_writer)])
async def add_holiday(
    term_id: int,
    date_jalali: str,
    title: str = "",
    session: AsyncSession = Depends(get_session),
):
    row = TermHoliday(term_id=term_id, holiday_date=from_jalali(date_jalali), title=title)
    session.add(row)
    await session.commit()
    return {"id": row.id}