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
    return [_to_read(s, await _group_ids(session, s.id)) for s in sections]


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
