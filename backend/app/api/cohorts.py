from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import StudentGroup
from app.schemas.common import ORMModel
from app.services.cohorts import upsert_cohorts

router = APIRouter(prefix="/cohorts", tags=["Cohorts"])


class CohortRow(BaseModel):
    entry_year: int = Field(ge=1300, le=1500)
    entry_semester: int = Field(ge=1, le=2)
    population: int = Field(ge=0, le=2000)


class CohortBulk(BaseModel):
    program_id: int
    rows: list[CohortRow]


class CohortRead(ORMModel):
    id: int
    code: str
    name: str
    program_id: int
    entry_year: int
    entry_semester: int
    population: int


@router.get("", response_model=list[CohortRead])
async def list_cohorts(program_id: int, session: AsyncSession = Depends(get_session)):
    stmt = (
        select(StudentGroup)
        .where(StudentGroup.program_id == program_id)
        .order_by(StudentGroup.entry_year.desc(), StudentGroup.entry_semester)
    )
    return list((await session.execute(stmt)).scalars().all())


@router.put("/bulk", response_model=list[CohortRead])
async def bulk_upsert(payload: CohortBulk, session: AsyncSession = Depends(get_session)):
    try:
        rows = [row.model_dump() for row in payload.rows]
        return await upsert_cohorts(session, payload.program_id, rows)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
