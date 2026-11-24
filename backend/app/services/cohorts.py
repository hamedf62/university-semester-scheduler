"""کد و نام گروه‌های ورودی + کوئری‌های مشترک."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Program, StudentGroup


def cohort_code(entry_year: int, entry_semester: int) -> str:
    """1402 + 1 -> "4021"؛ 1403 + 2 -> "4032"."""
    if entry_semester not in (1, 2):
        raise ValueError("entry_semester must be 1 or 2")
    return f"{entry_year % 1000}{entry_semester}"


def cohort_name(program_name: str, entry_year: int, entry_semester: int) -> str:
    term = {1: "نیمسال اول", 2: "نیمسال دوم"}[entry_semester]
    return f"{program_name} — ورودی {entry_year} {term}"


async def upsert_cohorts(session: AsyncSession, program_id: int, rows: list[dict]):
    program = await session.get(Program, program_id)
    if program is None:
        raise ValueError("program not found")

    created = []
    for row in rows:
        year = int(row["entry_year"])
        semester = int(row["entry_semester"])
        population = int(row["population"])
        if population < 0:
            raise ValueError("population must be >= 0")
        code = cohort_code(year, semester)

        existing = (
            await session.execute(
                select(StudentGroup).where(
                    StudentGroup.program_id == program_id, StudentGroup.code == code
                )
            )
        ).scalars().first()

        if existing is None:
            existing = StudentGroup(
                name=cohort_name(program.name, year, semester),
                code=code,
                program_id=program_id,
                entry_year=year,
                entry_semester=semester,
                current_semester=max(1, min(12, (1404 - year) * 2 + (1 - semester) + 1)),
                population=population,
            )
            session.add(existing)
        else:
            existing.population = population
            session.add(existing)
        created.append(existing)

    await session.commit()
    for row in created:
        await session.refresh(row)
    return created
