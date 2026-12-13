from typing import Any, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import func, select

from app.db import get_session
from app.models.auth import Role
from app.services.auth import require_role
from app.services.room_kinds import require_assignable_kind


def build_crud_router(
    *,
    model: Any,
    read_model: Any,
    write_model: Any,
    prefix: str,
    tag: str,
    search_fields: Sequence[str] = (),
    order_by: Any = None,
    delete_references: Sequence[Any] = (),
    kind_field: str | None = None,
    write_roles: tuple[Role, ...] = (Role.SCHEDULER, Role.EDUCATION_ADMIN),
) -> APIRouter:
    """CRUD یکنواخت برای موجودیت‌های ساده (بدون منطق دامنه).

    خواندن برای هر کاربر واردشده آزاد است؛ نوشتن فقط با نقش‌های `write_roles`
    انجام می‌شود. مرز نقش‌ها اینجا اعمال می‌شود نه در فرانت‌اند.
    """
    router = APIRouter(prefix=prefix, tags=[tag])
    guard = require_role(*write_roles)

    @router.get("")
    async def list_items(
        page: int = Query(1, ge=1),
        size: int = Query(50, ge=1, le=1000),
        q: str | None = None,
        session: AsyncSession = Depends(get_session),
    ):
        stmt = select(model)
        if q and search_fields:
            stmt = stmt.where(or_(*[getattr(model, f).contains(q) for f in search_fields]))
        total = (
            await session.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        rows = (
            (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()
        )
        return {
            "items": [read_model.model_validate(row).model_dump() for row in rows],
            "total": total,
            "page": page,
            "size": size,
        }

    @router.get("/{item_id}")
    async def get_item(item_id: int, session: AsyncSession = Depends(get_session)):
        row = await session.get(model, item_id)
        if row is None:
            raise HTTPException(404, "not found")
        return read_model.model_validate(row).model_dump()

    @router.post("", status_code=201, dependencies=[Depends(guard)])
    async def create_item(payload: write_model, session: AsyncSession = Depends(get_session)):  # type: ignore[valid-type]
        if kind_field:
            await require_assignable_kind(session, getattr(payload, kind_field))
        row = model(**payload.model_dump())
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return read_model.model_validate(row).model_dump()

    @router.put("/{item_id}", dependencies=[Depends(guard)])
    async def update_item(
        item_id: int,
        payload: write_model,  # type: ignore[valid-type]
        session: AsyncSession = Depends(get_session),
    ):
        row = await session.get(model, item_id)
        if row is None:
            raise HTTPException(404, "not found")
        if kind_field and kind_field in payload.model_fields_set:
            await require_assignable_kind(session, getattr(payload, kind_field), getattr(row, kind_field))
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(row, field, value)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return read_model.model_validate(row).model_dump()

    @router.delete("/{item_id}", status_code=204, dependencies=[Depends(guard)])
    async def delete_item(item_id: int, session: AsyncSession = Depends(get_session)):
        row = await session.get(model, item_id)
        if row is None:
            raise HTTPException(404, "not found")
        for reference in delete_references:
            if await session.scalar(select(reference).where(reference == item_id).limit(1)) is not None:
                raise HTTPException(409, "کلاس استفاده شده است؛ آن را بایگانی کنید.")
        await session.delete(row)
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            if not delete_references:
                raise
            raise HTTPException(409, "کلاس استفاده شده است؛ آن را بایگانی کنید.") from exc

    return router