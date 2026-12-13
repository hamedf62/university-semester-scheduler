from sqlalchemy import text
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.models import RoomKind

ROOM_KIND_SEEDS = {
    "normal": "آموزشی",
    "computer_site": "سایت کامپیوتر",
    "lab": "آزمایشگاه",
    "workshop": "کارگاه عمومی",
    "gallery": "گالری",
    "gym": "سالن ورزشی",
    "painting": "کارگاه نقاشی",
    "welding": "کارگاه جوشکاری",
    "electrical": "کارگاه برق",
}


async def seed_room_kinds(db: AsyncConnection | AsyncSession) -> None:
    """Insert missing built-ins in the caller's transaction; keep local edits."""
    await db.execute(text(
        "INSERT INTO room_kind (code, label, is_active) VALUES (:code, :label, TRUE) "
        "ON CONFLICT (code) DO NOTHING"
    ), [{"code": code, "label": label} for code, label in ROOM_KIND_SEEDS.items()])


async def require_assignable_kind(session: AsyncSession, code: str | None, previous: str | None = None) -> None:
    """Nullable overrides inherit; an archived assignment may be retained."""
    if code is None:
        return
    kind = await session.get(RoomKind, code)
    if kind is None or (not kind.is_active and previous != code):
        raise HTTPException(422, 'کاربری فضا ناشناخته یا غیرفعال است.')
