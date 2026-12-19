"""تبدیل (گروه ورودی → درس → استاد) به بخش‌های درسی قابل برنامه‌ریزی.

هر گروه درس یک استاد دارد؛ گروه‌هایی که یک درس مشترک با «همان استاد»
می‌گیرند فقط وقتی در یک بخش ادغام می‌شوند که جمعیتشان در بزرگ‌ترین کلاس
مناسب جا شود. درس مشترک با استاد متفاوت هرگز در یک بخش ادغام نمی‌شود.
"""

from collections import defaultdict
from dataclasses import dataclass
import math

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.models import (
    Course,
    Project,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TeacherCourse,
)
from app.models.auth import CohortCourse
from app.models.enums import RoomType
from app.schemas.policy import PlanningPolicy
from app.services.effective_kind import effective_room_kind, offering_kinds
from app.services.import_offerings import normalise
from app.services.term_data import active_classrooms


@dataclass(frozen=True)
class _CohortSlice:
    group_id: int
    population: int
    subgroup_index: int = 0
    subgroup_count: int = 1


def is_general_course(course: Course) -> bool:
    """تشخیص درس عمومی از نوع درس (`course_type`)؛ سایر دروس «مربوط به رشته» محسوب می‌شوند."""
    return "عمومی" in normalise(course.course_type)


def section_population_limit(course: Course, policy: PlanningPolicy, room_capacity: int) -> int:
    """سقف مجاز جمعیت هر گروه درسی بر اساس عمومی/تخصصی بودن درس، سیاست پروژه و ظرفیت کلاس."""
    is_general = is_general_course(course)
    policy_cap = policy.max_general_section_population if is_general else policy.max_section_population
    bounds = [policy_cap]
    if room_capacity > 0:
        bounds.append(room_capacity)
    # پیش‌فرض شناسنامهٔ درس (۸۰) نباید سقف دروس عمومی (۱۰۰) را به پایین بکشد.
    if course.max_population and course.max_population > 0:
        if not (is_general and course.max_population == 80):
            bounds.append(course.max_population)
    return min(bounds)


def balanced_group_sizes(population: int, max_size: int) -> list[int]:
    """جمعیت بیش از حد نصاب را به k گروه متعادل (k = ceil(pop / max_size)) تقسیم می‌کند."""
    if max_size <= 0 or population <= max_size:
        return [population]
    count = math.ceil(population / max_size)
    base, rem = divmod(population, count)
    return [base + 1] * rem + [base] * (count - rem)


async def generate_sections(
    session: AsyncSession, project_id: int, program_id: int | None = None, replace: bool = False
) -> int:
    """بخش‌ها را از پیوندهای گروه-درس می‌سازد و تعداد بخش‌های ساخته‌شده را برمی‌گرداند."""
    links = (
        await session.execute(
            select(CohortCourse).where(CohortCourse.project_id == project_id)
        )
    ).scalars().all()
    if program_id is not None:
        allowed = set(
            (
                await session.execute(
                    select(StudentGroup.id).where(StudentGroup.program_id == program_id)
                )
            )
            .scalars()
            .all()
        )
        links = [link for link in links if link.group_id in allowed]
    if not links:
        return 0

    missing = sorted({link.course_id for link in links if link.teacher_id is None})
    if missing:
        raise HTTPException(
            422,
            "برای این درس‌ها استاد انتخاب نشده است: "
            + "، ".join(f"#{cid}" for cid in missing[:10])
            + ". در گام «دروس هر گروه» استاد هر درس را انتخاب کنید.",
        )

    courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}
    groups = {g.id: g for g in (await session.execute(select(StudentGroup))).scalars().all()}
    teachers = {
        t.id: t for t in (await session.execute(select(Teacher).where(Teacher.is_active))).scalars().all()
    }
    capable = {
        (link.teacher_id, link.course_id)
        for link in (
            await session.execute(
                select(TeacherCourse).where(TeacherCourse.project_id == project_id)
            )
        ).scalars().all()
    }
    for link in links:
        if link.teacher_id not in teachers:
            raise HTTPException(
                422, f"استاد گروه درس #{link.course_id} حذف یا غیرفعال شده است؛ دوباره انتخاب کنید."
            )
        if (link.teacher_id, link.course_id) not in capable:
            raise HTTPException(
                422,
                f"استاد «{teachers[link.teacher_id].name}» برای درس "
                f"«{courses[link.course_id].name if link.course_id in courses else link.course_id}» "
                "تعریف نشده است.",
            )

    rooms = await active_classrooms(session, project_id)
    term_kinds = await offering_kinds(session, project_id)
    project = await session.get(Project, project_id)
    policy = (
        PlanningPolicy.model_validate_json(project.policy_json)
        if project is not None and project.policy_json
        else PlanningPolicy()
    )
    sizes: dict[str, int] = {}
    for room in rooms:
        kind = _kind(room)
        sizes[kind] = max(sizes.get(kind, 0), room.capacity)

    # کلید دوتایی (درس، استاد): یک درس می‌تواند چند استاد داشته باشد.
    by_offering: dict[tuple[int, int], list] = defaultdict(list)
    for link in links:
        by_offering[(link.course_id, link.teacher_id or 0)].append(link)
    course_ids = sorted({course_id for course_id, _ in by_offering})

    if replace:
        existing = (
            (
                await session.execute(
                    select(Section).where(
                        Section.project_id == project_id, Section.course_id.in_(course_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        for section in existing:
            await session.execute(
                delete(SectionGroup).where(SectionGroup.section_id == section.id)
            )
            await session.delete(section)
        await session.commit()

    # بخش‌هایی که از قبل برای این (درس، استاد)ها وجود دارند دست‌نخورده می‌مانند
    already = set(
        (
            await session.execute(
                select(Section.course_id, Section.teacher_id).where(
                    Section.project_id == project_id, Section.course_id.in_(course_ids)
                )
            )
        ).all()
    )

    created = 0
    for (course_id, teacher_id), rows in by_offering.items():
        course = courses.get(course_id)
        if course is None or (course_id, teacher_id) in already:
            continue

        kind = effective_room_kind(None, term_kinds.get(course_id), course.required_room_type)
        room_capacity = sizes.get(kind, 0)
        capacity = section_population_limit(course, policy, room_capacity)

        # ورودی‌های بزرگ‌تر از سقف به‌طور متناسب به ۲ یا ۳ گروه (یا بیشتر) شکسته می‌شوند؛
        # سپس گروه‌های کوچک هم‌استاد با first-fit decreasing تا سقف `capacity` ادغام می‌شوند.
        items: list[_CohortSlice] = []
        for row in sorted(rows, key=lambda r: (-r.population, r.group_id)):
            parts = balanced_group_sizes(row.population, capacity)
            if len(parts) == 1:
                items.append(_CohortSlice(group_id=row.group_id, population=parts[0]))
            else:
                for idx, part_pop in enumerate(parts, start=1):
                    items.append(
                        _CohortSlice(
                            group_id=row.group_id,
                            population=part_pop,
                            subgroup_index=idx,
                            subgroup_count=len(parts),
                        )
                    )

        bins: list[list[_CohortSlice]] = []
        for item in sorted(items, key=lambda it: (-it.population, it.group_id, it.subgroup_index)):
            if item.subgroup_count > 1:
                # بخش‌های حاصل از شکست یک ورودی پرجمعیت جدا نگه داشته می‌شوند تا توازن حفظ شود.
                bins.append([item])
                continue
            for bucket in bins:
                if (
                    capacity
                    and not any(existing.group_id == item.group_id for existing in bucket)
                    and sum(existing.population for existing in bucket) + item.population <= capacity
                ):
                    bucket.append(item)
                    break
            else:
                bins.append([item])

        for index, bucket in enumerate(bins, start=1):
            section = Section(
                project_id=project_id,
                course_id=course_id,
                teacher_id=teacher_id,
                code=f"{index:02d}",
                population=sum(item.population for item in bucket),
                required_room_type=None,
            )
            session.add(section)
            await session.flush()
            for item in bucket:
                if item.group_id in groups:
                    session.add(
                        SectionGroup(
                            section_id=section.id,
                            group_id=item.group_id,
                            subgroup_index=item.subgroup_index,
                            subgroup_count=item.subgroup_count,
                        )
                    )
            created += 1

    await session.commit()
    return created


def _kind(room) -> str:
    return room.type.value if isinstance(room.type, RoomType) else str(room.type or "normal")


async def small_cohorts_report(
    session: AsyncSession, project_id: int, min_population: int | None = None
) -> dict:
    """گروه‌های ورودی زیر حد نصاب (پیش‌فرض ۱۰ نفر) که باید با گروه‌های دیگر تلفیق شوند."""
    from app.models import Program, ProjectCohort

    project = await session.get(Project, project_id)
    policy = (
        PlanningPolicy.model_validate_json(project.policy_json)
        if project is not None and project.policy_json
        else PlanningPolicy()
    )
    threshold = policy.min_cohort_population if min_population is None else min_population

    programs = {p.id: p for p in (await session.execute(select(Program))).scalars().all()}
    groups = list((await session.execute(select(StudentGroup))).scalars().all())
    overrides = {
        row.group_id: row
        for row in (
            await session.execute(
                select(ProjectCohort).where(ProjectCohort.project_id == project_id)
            )
        ).scalars().all()
    }
    sections = {
        s.id: s
        for s in (
            await session.execute(select(Section).where(Section.project_id == project_id))
        ).scalars().all()
    }
    group_sections: dict[int, list[Section]] = defaultdict(list)
    if sections:
        links = (
            await session.execute(
                select(SectionGroup).where(SectionGroup.section_id.in_(list(sections.keys())))
            )
        ).scalars().all()
        for link in links:
            if link.section_id in sections:
                group_sections[link.group_id].append(sections[link.section_id])

    items = []
    for group in sorted(groups, key=lambda g: (g.program_id, -g.entry_year, g.entry_semester)):
        override = overrides.get(group.id)
        pop = override.population if override is not None else group.population
        if pop >= threshold:
            continue
        sec_list = group_sections.get(group.id, [])
        standalone_small = sum(1 for s in sec_list if s.population < threshold)
        program = programs.get(group.program_id)
        items.append(
            {
                "group_id": group.id,
                "code": group.code,
                "name": group.name,
                "program_id": group.program_id,
                "program_name": program.name if program else "",
                "entry_year": group.entry_year,
                "entry_semester": group.entry_semester,
                "current_semester": group.current_semester,
                "population": pop,
                "deficit": threshold - pop,
                "section_count": len(sec_list),
                "standalone_small_sections": standalone_small,
                "note": override.note if override is not None else "",
            }
        )

    return {
        "project_id": project_id,
        "min_cohort_population": threshold,
        "count": len(items),
        "items": items,
    }