from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import RoomKind
from app.models.auth import Role
from app.services.auth import require_role

router = APIRouter(prefix="/room-kinds", tags=["Room kinds"])
planner = [Depends(require_role(Role.SCHEDULER))]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class KindCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    code: str = Field(pattern=r'^[a-z][a-z0-9_]{0,63}$')
    label: Label
    is_active: bool = True


class KindPatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    label: Label | None = None
    is_active: bool | None = None

    @field_validator('label', 'is_active')
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError('مقدار تهی مجاز نیست.')
        return value


@router.get('', response_model=list[RoomKind])
async def list_kinds(session: AsyncSession = Depends(get_session)):
    return (await session.scalars(select(RoomKind).order_by(RoomKind.code))).all()


@router.post('', status_code=201, response_model=RoomKind, dependencies=planner)
async def create_kind(payload: KindCreate, session: AsyncSession = Depends(get_session)):
    row = RoomKind(**payload.model_dump())
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, 'این کد از قبل وجود دارد.') from exc
    await session.refresh(row)
    return row


@router.patch('/{code}', response_model=RoomKind, dependencies=planner)
async def update_kind(code: str, payload: KindPatch, session: AsyncSession = Depends(get_session)):
    row = await session.get(RoomKind, code)
    if row is None:
        raise HTTPException(404, 'کاربری پیدا نشد.')
    if code == 'normal' and payload.is_active is False:
        raise HTTPException(409, 'کاربری آموزشی باید فعال بماند.')
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    await session.commit()
    await session.refresh(row)
    return row
