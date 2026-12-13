"""از انتخاب دروس گروه‌ها تا بخش‌های قابل برنامه‌ریزی."""

from sqlmodel import select

from app.models import (
    Classroom,
    Course,
    Faculty,
    Program,
    Section,
    SectionGroup,
    StudentGroup,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
)
from app.models.auth import CohortCourse
from app.models.enums import Degree, RoomType
from app.services.autoteacher import assign_teachers
from app.services.sections_from_cohorts import generate_sections


async def _seed(session, capacities, populations):
    faculty = Faculty(name="فنی", code="ENG")
    session.add(faculty)
    await session.commit()
    program = Program(
        name="کامپیوتر", code="CE", faculty_id=faculty.id, degree=Degree.BACHELOR
    )
    session.add(program)
    await session.commit()

    for index, capacity in enumerate(capacities):
        session.add(
            Classroom(
                name=f"کلاس {index}",
                code=f"R{index}",
                capacity=capacity,
                type=RoomType.NORMAL,
            )
        )
    course = Course(code="CE101", name="برنامه‌نویسی", units=3, required_room_type=RoomType.NORMAL)
    session.add(course)
    await session.commit()

    groups = []
    for index, population in enumerate(populations):
        group = StudentGroup(
            name=f"گروه {index}",
            code=f"G{index}",
            program_id=program.id,
            entry_year=1402 + index,
            entry_semester=1,
            population=population,
        )
        session.add(group)
        groups.append(group)
    await session.commit()

    teacher = Teacher(first_name="رضا", last_name="استاد", name="رضا استاد", code="T1")
    session.add(teacher)
    await session.commit()
    session.add(TeacherCourse(project_id=1, teacher_id=teacher.id, course_id=course.id))
    session.add(
        TeacherAvailability(
            teacher_id=teacher.id,
            project_id=1,
            day_of_week=0,
            start_ordinal=0,
            end_ordinal=5,
        )
    )
    await session.commit()
    return program, course, groups, teacher


async def _link(session, groups, course, teacher, project_id=1):
    for group in groups:
        session.add(
            CohortCourse(
                project_id=project_id,
                group_id=group.id,
                course_id=course.id,
                teacher_id=teacher.id,
                population=group.population,
            )
        )
    await session.commit()


async def test_shared_course_merges_when_capacity_allows(session):
    program, course, groups, teacher = await _seed(session, capacities=[60], populations=[20, 25])
    await _link(session, groups, course, teacher)

    created = await generate_sections(session, project_id=1, program_id=program.id)
    assert created == 1

    sections = (await session.execute(select(Section))).scalars().all()
    assert len(sections) == 1
    assert sections[0].population == 45
    assert sections[0].teacher_id == teacher.id
    links = (await session.execute(select(SectionGroup))).scalars().all()
    assert {link.group_id for link in links} == {g.id for g in groups}


async def test_shared_course_splits_when_capacity_is_tight(session):
    program, course, groups, teacher = await _seed(session, capacities=[30], populations=[20, 25])
    await _link(session, groups, course, teacher)

    created = await generate_sections(session, project_id=1, program_id=program.id)
    assert created == 2

    sections = (await session.execute(select(Section))).scalars().all()
    assert sorted(s.population for s in sections) == [20, 25]
    assert len({s.code for s in sections}) == 2


async def test_term_kind_guides_generation_and_instance(session):
    from app.models.auth import TermCourse
    from app.services.instance_builder import build_instance

    _, course, groups, teacher = await _seed(session, capacities=[80], populations=[20, 20])
    course.units = 2
    a = TermCourse(project_id=1, course_id=course.id, required_room_type='computer_site')
    session.add_all([a, TermCourse(project_id=2, course_id=course.id, required_room_type='normal'),
                     Classroom(code='site', name='site', type=RoomType.COMPUTER_SITE, capacity=30)])
    await _link(session, groups, course, teacher)
    assert await generate_sections(session, project_id=1) == 2
    sections = (await session.execute(select(Section))).scalars().all()
    assert [s.required_room_type for s in sections] == [None, None]
    assert [m.room_kind for m in (await build_instance(session, 1)).meetings] == ['computer_site'] * 2
    sections[0].required_room_type = 'normal'
    a.required_room_type = 'lab'
    await session.commit()
    instance = await build_instance(session, 1)
    assert {m.section_id: m.room_kind for m in instance.meetings} == {
        sections[0].id: 'normal', sections[1].id: 'lab'}


async def test_generate_is_idempotent(session):
    program, course, groups, teacher = await _seed(session, capacities=[60], populations=[20])
    await _link(session, groups, course, teacher)

    assert await generate_sections(session, project_id=1, program_id=program.id) == 1
    assert await generate_sections(session, project_id=1, program_id=program.id) == 0


async def test_replace_rebuilds(session):
    program, course, groups, teacher = await _seed(session, capacities=[60], populations=[20])
    await _link(session, groups, course, teacher)
    await generate_sections(session, project_id=1, program_id=program.id)

    assert await generate_sections(session, project_id=1, program_id=program.id, replace=True) == 1
    sections = (await session.execute(select(Section))).scalars().all()
    assert len(sections) == 1


async def test_two_teachers_get_separate_sections(session):
    """یک درس با دو استاد → دو گروه درس، نه یکی؛ استاد در بخش حفظ می‌شود."""
    program, course, groups, teacher = await _seed(session, capacities=[200], populations=[20, 20])
    second = Teacher(first_name="مریم", last_name="دوم", name="مریم دوم", code="T2")
    session.add(second)
    await session.commit()
    session.add(TeacherCourse(project_id=1, teacher_id=second.id, course_id=course.id))
    await session.commit()

    session.add(
        CohortCourse(
            project_id=1,
            group_id=groups[0].id,
            course_id=course.id,
            teacher_id=teacher.id,
            population=20,
        )
    )
    session.add(
        CohortCourse(
            project_id=1,
            group_id=groups[1].id,
            course_id=course.id,
            teacher_id=second.id,
            population=20,
        )
    )
    await session.commit()

    assert await generate_sections(session, project_id=1, program_id=program.id) == 2
    sections = (await session.execute(select(Section))).scalars().all()
    assert {s.teacher_id for s in sections} == {teacher.id, second.id}


async def test_missing_teacher_blocks_generation(session):
    import pytest
    from fastapi import HTTPException

    program, course, groups, teacher = await _seed(session, capacities=[60], populations=[20])
    session.add(
        CohortCourse(project_id=1, group_id=groups[0].id, course_id=course.id, population=20)
    )
    await session.commit()

    with pytest.raises(HTTPException) as caught:
        await generate_sections(session, project_id=1, program_id=program.id)
    assert caught.value.status_code == 422


async def test_teacher_assignment_respects_capability(session):
    program, course, groups, qualified = await _seed(session, capacities=[60], populations=[20])
    unqualified = Teacher(first_name="بی", last_name="ربط", name="بی ربط", code="T2")
    session.add(unqualified)
    await session.commit()
    await _link(session, groups, course, qualified)

    session.add(CohortCourse(project_id=1, group_id=groups[0].id, course_id=course.id, population=20))
    session.add(Section(project_id=1, course_id=course.id, code="01", population=20))
    await session.commit()

    assert await assign_teachers(session, project_id=1) == 1
    section = (
        await session.execute(select(Section).where(Section.code == "01"))
    ).scalars().one()
    assert section.teacher_id == qualified.id