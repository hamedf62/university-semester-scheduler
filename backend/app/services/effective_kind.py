from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models.auth import TermCourse


def effective_room_kind(section: str | None, term: str | None, course: str) -> str:
    return section or term or course


async def offering_kinds(session: AsyncSession, project_id: int) -> dict[int, str | None]:
    return dict((await session.execute(
        select(TermCourse.course_id, TermCourse.required_room_type)
        .where(TermCourse.project_id == project_id)
    )).all())
