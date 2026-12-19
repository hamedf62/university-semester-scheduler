"""کد و نام گروه‌های ورودی + کوئری‌های مشترک."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Program, StudentGroup


def parse_term_code(term_code: str) -> tuple[int, int]:
    """تبدیل کد ترم ورودی گلستان به (سال شمسی، نیمسال): e.g. '4051' -> (1405, 1)."""
    raw = str(term_code).strip()
    if len(raw) == 4 and raw.isdigit():
        year = 1000 + int(raw[:3])
        semester = int(raw[3])
        if semester in (1, 2):
            return year, semester
    if "-" in raw:
        parts = raw.split("-", 1)
        if len(parts[0]) == 4 and parts[0].isdigit() and parts[1] in ("1", "2"):
            return int(parts[0]), int(parts[1])
    raise ValueError(f"invalid entry term code: {term_code!r}")


def semester_number(
    entry_year: int, entry_semester: int, target_year: int = 1405, target_semester: int = 1
) -> int:
    """شمارهٔ ترم تحصیلی دانشجو در نیمسال هدف (از ۱ تا ۱۲)."""
    return max(1, min(12, (target_year - entry_year) * 2 + (target_semester - entry_semester) + 1))


def cohort_code(entry_year: int, entry_semester: int) -> str:
    """1402 + 1 -> "4021"؛ 1403 + 2 -> "4032"."""
    if entry_semester not in (1, 2):
        raise ValueError("entry_semester must be 1 or 2")
    return f"{entry_year % 1000}{entry_semester}"


def cohort_name(program_name: str, entry_year: int, entry_semester: int) -> str:
    term = {1: "نیمسال اول", 2: "نیمسال دوم"}[entry_semester]
    return f"{program_name} — ورودی {entry_year} {term}"


def needs_merge(population: int, min_population: int = 10) -> bool:
    """گروه‌های زیر حد نصاب (پیش‌فرض ۱۰ نفر) باید با گروه دیگر تلفیق شوند."""
    return 0 < population < min_population


async def upsert_cohorts(
    session: AsyncSession,
    program_id: int,
    rows: list[dict],
    *,
    target_year: int = 1405,
    target_semester: int = 1,
):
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
                current_semester=semester_number(year, semester, target_year, target_semester),
                population=population,
            )
            session.add(existing)
        else:
            existing.population = population
            existing.current_semester = semester_number(year, semester, target_year, target_semester)
            session.add(existing)
        created.append(existing)

    await session.commit()
    for row in created:
        await session.refresh(row)
    return created
