from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import delete, select

from app.db import get_session
from app.models import Section, SectionGroup
from app.schemas.teaching import SectionRead, SectionWrite

router = APIRouter(prefix="/sections", tags=["Sections"])


def _to_read(section: Section, group_ids: List[int]) -> dict:
    parity = section.week_parity
    return {
        "id": section.id,
        "project_id": section.project_id,
        "course_id": section.course_id,
        "teacher_id": section.teacher_id,
        "code": section.code,
        "population": section.population,
        "meetings_override": section.meetings_override,
        "required_room_type": (
            section.required_room_type.value
            if hasattr(section.required_room_type, "value")
            else section.required_room_type
        ),
        "week_parity": parity.value if hasattr(parity, "value") else str(parity),
        "notes": section.notes,
        "group_ids": group_ids,
    }


async def _group_ids(session: AsyncSession, section_id: int) -> List[int]:
    stmt = select(SectionGroup.group_id).where(SectionGroup.section_id == section_id)
    return list((await session.execute(stmt)).scalars().all())


@router.get("", response_model=List[SectionRead])
async def list_sections(project_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(Section).where(Section.project_id == project_id).order_by(Section.id)
    sections = (await session.execute(stmt)).scalars().all()
    # یک پرسش به‌جای یکی به‌ازای هر بخش: با ۱۱۱۸ بخش، نسخهٔ تنبل ۱۱۱۸
    # رفت‌وبرگشت دیتابیس داشت و صفحهٔ پروژه چند ثانیه معطل می‌شد.
    group_rows = (
        await session.execute(
            select(SectionGroup.section_id, SectionGroup.group_id).where(
                SectionGroup.section_id.in_([s.id for s in sections])
            )
        )
    ).all()
    groups: dict[int, List[int]] = {}
    for section_id, group_id in group_rows:
        groups.setdefault(section_id, []).append(group_id)
    return [_to_read(s, groups.get(s.id, [])) for s in sections]


_PARITY_FA = {"both": "هر دو هفته", "odd": "فرد", "even": "زوج"}


@router.get("/view")
async def sections_view(
    project_id: int,
    q: str = "",
    department: str = "",
    page: int = 1,
    size: int = 50,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """فهرست صفحه‌بندی‌شدهٔ بخش‌ها همراه نام درس/استاد و گروه آموزشی.

    صفحهٔ پروژه باید ۱۱۱۸ بخش را با جستجو و فیلتر گروه آموزشی نشان دهد؛
    فهرست خام `SectionRead` نام درس و استاد را ندارد و کلاینت مجبور می‌شد
    چند هزار رکورد را برای ساخت نقشه‌ها بگیرد.
    """
    from sqlalchemy import func, or_

    from app.models import Course, Teacher

    conditions = [Section.project_id == project_id]
    if department:
        conditions.append(Course.department == department)
    needle = q.strip()
    if needle:
        conditions.append(
            or_(
                Course.name.contains(needle),
                Course.code.contains(needle),
                Section.code.contains(needle),
            )
        )

    base = select(Section, Course).join(Course, Course.id == Section.course_id).where(*conditions)
    total = (
        await session.execute(
            select(func.count()).select_from(Section).join(Course, Course.id == Section.course_id).where(*conditions)
        )
    ).scalar_one()

    rows = (
        await session.execute(
            base.order_by(Course.department, Course.code, Section.code)
            .offset(max(0, page - 1) * size)
            .limit(size)
        )
    ).all()

    teacher_ids = {section.teacher_id for section, _ in rows if section.teacher_id}
    names: dict[int, str] = {}
    if teacher_ids:
        names = {
            teacher.id: teacher.name
            for teacher in (
                await session.execute(select(Teacher).where(Teacher.id.in_(teacher_ids)))
            )
            .scalars()
            .all()
        }

    items = []
    for section, course in rows:
        units = course.units or 2
        meetings = section.meetings_override or (units // 2 + units % 2)
        items.append(
            {
                "id": section.id,
                "code": section.code,
                "course_code": course.code,
                "course_name": course.name,
                "units": units,
                "degree": "—",
                "department": course.department,
                "teacher_id": section.teacher_id,
                "teacher_name": names.get(section.teacher_id or 0, ""),
                "population": section.population,
                "meetings": meetings,
                "week_parity": _PARITY_FA.get(getattr(section.week_parity, "value", str(section.week_parity)), ""),
                "required_room_type": section.required_room_type,
                "notes": section.notes,
            }
        )
    return {"items": items, "total": total, "page": page, "size": size}


@router.post("", response_model=SectionRead, status_code=201)
async def create_section(
    project_id: int, payload: SectionWrite, session: AsyncSession = Depends(get_session)
):
    section = Section(project_id=project_id, **payload.model_dump(exclude={"group_ids"}))
    session.add(section)
    await session.flush()
    for group_id in payload.group_ids:
        session.add(SectionGroup(section_id=section.id, group_id=group_id))
    await session.commit()
    await session.refresh(section)
    return _to_read(section, payload.group_ids)


@router.put("/{section_id}", response_model=SectionRead)
async def update_section(
    section_id: int, payload: SectionWrite, session: AsyncSession = Depends(get_session)
):
    section = await session.get(Section, section_id)
    if section is None:
        raise HTTPException(404, "section not found")
    for field, value in payload.model_dump(exclude={"group_ids"}).items():
        setattr(section, field, value)
    await session.execute(delete(SectionGroup).where(SectionGroup.section_id == section_id))
    for group_id in payload.group_ids:
        session.add(SectionGroup(section_id=section_id, group_id=group_id))
    session.add(section)
    await session.commit()
    await session.refresh(section)
    return _to_read(section, payload.group_ids)


@router.delete("/{section_id}", status_code=204)
async def delete_section(section_id: int, session: AsyncSession = Depends(get_session)):
    await session.execute(delete(SectionGroup).where(SectionGroup.section_id == section_id))
    section = await session.get(Section, section_id)
    if section is None:
        raise HTTPException(404, "section not found")
    await session.delete(section)
    await session.commit()
