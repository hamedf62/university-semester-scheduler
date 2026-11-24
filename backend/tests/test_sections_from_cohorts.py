"""از انتخاب دروس گروه‌ها تا بخش‌های قابل برنامه‌ریزی."""

from app.models import Classroom, Course, Faculty, Program, Section, SectionGroup, StudentGroup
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
    return program, course, groups


async def test_shared_course_merges_when_capacity_allows(session):
    program, course, groups = await _seed(session, capacities=[60], populations=[20, 25])
    for group in groups:
        session.add(
            CohortCourse(
                project_id=1, group_id=group.id, course_id=course.id, population=group.population
            )
        )
    await session.commit()

    created = await generate_sections(session, project_id=1, program_id=program.id)
    assert created == 1

    sections = (await session.execute(__import__("sqlmodel").select(Section))).scalars().all()
    assert len(sections) == 1
    assert sections[0].population == 45
    links = (await session.execute(__import__("sqlmodel").select(SectionGroup))).scalars().all()
    assert {link.group_id for link in links} == {g.id for g in groups}


async def test_shared_course_splits_when_capacity_is_tight(session):
    program, course, groups = await _seed(session, capacities=[30], populations=[20, 25])
    for group in groups:
        session.add(
            CohortCourse(
                project_id=1, group_id=group.id, course_id=course.id, population=group.population
            )
        )
    await session.commit()

    created = await generate_sections(session, project_id=1, program_id=program.id)
    assert created == 2

    sections = (await session.execute(__import__("sqlmodel").select(Section))).scalars().all()
    assert sorted(s.population for s in sections) == [20, 25]
    assert len({s.code for s in sections}) == 2


async def test_generate_is_idempotent(session):
    program, course, groups = await _seed(session, capacities=[60], populations=[20])
    session.add(
        CohortCourse(
            project_id=1, group_id=groups[0].id, course_id=course.id, population=20
        )
    )
    await session.commit()

    assert await generate_sections(session, project_id=1, program_id=program.id) == 1
    assert await generate_sections(session, project_id=1, program_id=program.id) == 0


async def test_replace_rebuilds(session):
    program, course, groups = await _seed(session, capacities=[60], populations=[20])
    session.add(
        CohortCourse(
            project_id=1, group_id=groups[0].id, course_id=course.id, population=20
        )
    )
    await session.commit()
    await generate_sections(session, project_id=1, program_id=program.id)

    assert await generate_sections(session, project_id=1, program_id=program.id, replace=True) == 1
    sections = (await session.execute(__import__("sqlmodel").select(Section))).scalars().all()
    assert len(sections) == 1


async def test_teacher_assignment_respects_capability(session):
    from app.models import Teacher, TeacherCourse

    program, course, groups = await _seed(session, capacities=[60], populations=[20])
    qualified = Teacher(name="واجد شرط", code="T1")
    unqualified = Teacher(name="بی‌ربط", code="T2")
    session.add_all([qualified, unqualified])
    await session.commit()
    session.add(TeacherCourse(teacher_id=qualified.id, course_id=course.id))
    session.add(
        CohortCourse(project_id=1, group_id=groups[0].id, course_id=course.id, population=20)
    )
    await session.commit()

    section = Section(project_id=1, course_id=course.id, code="01", population=20)
    session.add(section)
    await session.commit()

    assert await assign_teachers(session, project_id=1) == 1
    await session.refresh(section)
    assert section.teacher_id == qualified.id