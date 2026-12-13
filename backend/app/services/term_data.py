"""داده‌های ترم‌محور مشترک: کلاس‌های فعال و جمعیت گروه‌ها.

کلاس و گروه ورودی سراسری تعریف می‌شوند، ولی هر ترم می‌تواند کلاسی را کنار
بگذارد (`ProjectRoomState`) یا جمعیت گروه را به‌روز کند (`ProjectCohort`).
همهٔ مسیرهای برنامه‌ریزی باید از همین دو تابع بخوانند تا «پیش‌بینی» و «اجرا»
و «گزارش پیشرفت» یک عدد ببینند.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Classroom, Project, ProjectCohort, ProjectRoomState, StudentGroup


async def active_classrooms(session: AsyncSession, project_id: int) -> list[Classroom]:
    """کلاس‌های سراسریِ فعال که در این ترم غیرفعال نشده‌اند (و متناسب با دانشکدهٔ پروژه)."""
    project = await session.get(Project, project_id)
    stmt = select(Classroom).where(Classroom.is_active)
    if project is not None and project.faculty_id is not None:
        stmt = stmt.where(
            (Classroom.faculty_id == project.faculty_id) | (Classroom.faculty_id.is_(None))
        )
    rooms = list((await session.execute(stmt)).scalars().all())
    disabled = set(
        (
            await session.execute(
                select(ProjectRoomState.classroom_id)
                .where(ProjectRoomState.project_id == project_id)
                .where(ProjectRoomState.is_active.is_(False))
            )
        )
        .scalars()
        .all()
    )
    return [room for room in rooms if room.id not in disabled]


async def group_populations(session: AsyncSession, project_id: int) -> dict[int, int]:
    """جمعیت هر گروه در این ترم؛ نبودِ ردیف یعنی مقدار سراسری گروه."""
    sizes = {
        group.id: group.population
        for group in (await session.execute(select(StudentGroup))).scalars().all()
    }
    for row in (
        await session.execute(
            select(ProjectCohort).where(ProjectCohort.project_id == project_id)
        )
    ).scalars().all():
        sizes[row.group_id] = row.population
    return sizes