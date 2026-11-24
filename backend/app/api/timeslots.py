from typing import List

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import TimeSlot

router = APIRouter(prefix="/timeslots", tags=["TimeSlots"])


class SlotBody(BaseModel):
    day_of_week: int
    ordinal: int
    start_time: str
    end_time: str
    weight: int = 4


class SlotRead(SlotBody):
    id: int


@router.get("", response_model=List[SlotRead])
async def list_slots(session: AsyncSession = Depends(get_session)):
    stmt = select(TimeSlot).order_by(TimeSlot.day_of_week, TimeSlot.ordinal)
    return list((await session.execute(stmt)).scalars().all())


@router.put("", status_code=204)
async def replace_slots(body: List[SlotBody], session: AsyncSession = Depends(get_session)):
    await session.execute(delete(TimeSlot))
    for slot in body:
        session.add(TimeSlot(**slot.model_dump()))
    await session.commit()
