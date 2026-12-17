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


async def test_large_cohort_splits_into_two_and_three_balanced_groups(session):
    """دروس رشته با سقف پیش‌فرض ۴۵: ۸۰ نفر ← دو گروه ۴۰؛ ۱۰۰ نفر ← سه گروه ۳۴/۳۳/۳۳."""
    from app.models import Project, Term
    from app.models.enums import SemesterType
    from app.services.instance_builder import build_instance
    from datetime import date

    term = Term(code="1405-1", year=1405, semester=SemesterType.FIRST, start_date=date(2026, 9, 23), end_date=date(2027, 1, 20))
    session.add(term)
    await session.flush()
    project = Project(id=1, name="۴۰۵۱", term_id=term.id)
    session.add(project)
    await session.commit()

    # حتی وقتی سالن ۱۲۰ نفره وجود دارد، سقف دروس رشته ۴۵ نفر است (۸۰→۲ گروه، ۱۰۰→۳ گروه).
    program, course1, groups, teacher = await _seed(session, capacities=[120], populations=[80, 100])
    course2 = Course(code="BM102", name="اقتصاد خرد", units=2, required_room_type=RoomType.NORMAL, course_type="تخصصی")
    session.add(course2)
    await session.commit()
    session.add(TeacherCourse(project_id=1, teacher_id=teacher.id, course_id=course2.id))
    await session.commit()

    await _link(session, [groups[0]], course1, teacher)
    await _link(session, [groups[1]], course2, teacher)

    created = await generate_sections(session, project_id=1, program_id=program.id)
    assert created == 5

    sec1 = (await session.execute(select(Section).where(Section.course_id == course1.id).order_by(Section.code))).scalars().all()
    sec2 = (await session.execute(select(Section).where(Section.course_id == course2.id).order_by(Section.code))).scalars().all()
    assert [s.population for s in sec1] == [40, 40]
    assert [s.population for s in sec2] == [34, 33, 33]

    links1 = (
        await session.execute(
            select(SectionGroup).where(SectionGroup.section_id.in_([s.id for s in sec1])).order_by(SectionGroup.subgroup_index)
        )
    ).scalars().all()
    assert [(l.subgroup_index, l.subgroup_count) for l in links1] == [(1, 2), (2, 2)]

    # در Instance ساخته‌شده، زیرگروه ۱ و ۲ تداخل کاذب ندارند.
    inst = await build_instance(session, 1)
    by_sec = {}
    for m in inst.meetings:
        by_sec.setdefault(m.section_id, m.group_ids)
    assert by_sec[sec1[0].id] != by_sec[sec1[1].id]
    assert not (set(by_sec[sec1[0].id]) & set(by_sec[sec1[1].id]))


async def test_general_course_allows_100_while_major_splits_at_45(session):
    """دروس عمومی تا ۱۰۰ نفر یک بخش می‌مانند، ولی دروس رشته در سقف ۴۵ نفر تقسیم می‌شوند."""
    from datetime import date
    from app.models import Project, Term
    from app.models.enums import SemesterType

    term = Term(code="1405-1", year=1405, semester=SemesterType.FIRST, start_date=date(2026, 9, 23), end_date=date(2027, 1, 20))
    session.add(term)
    await session.flush()
    session.add(Project(id=1, name="عمومی-رشته", term_id=term.id))
    await session.commit()

    program, major_course, groups, teacher = await _seed(session, capacities=[120], populations=[95])
    major_course.course_type = "تخصصی"
    gen_course = Course(code="GN101", name="اندیشه اسلامی", units=2, required_room_type=RoomType.NORMAL, course_type="عمومی")
    gen_over = Course(code="GN102", name="فارسی عمومی", units=2, required_room_type=RoomType.NORMAL, course_type="عمومی")
    session.add_all([gen_course, gen_over])
    await session.commit()
    session.add_all([
        TeacherCourse(project_id=1, teacher_id=teacher.id, course_id=gen_course.id),
        TeacherCourse(project_id=1, teacher_id=teacher.id, course_id=gen_over.id),
    ])
    await session.commit()

    await _link(session, [groups[0]], major_course, teacher)
    await _link(session, [groups[0]], gen_course, teacher)
    g2 = StudentGroup(name="گروه ۱۲۰", code="G120", program_id=program.id, entry_year=1404, entry_semester=1, population=120)
    session.add(g2)
    await session.commit()
    await _link(session, [g2], gen_over, teacher)

    assert await generate_sections(session, project_id=1, program_id=program.id) == 6
    maj_secs = (await session.execute(select(Section).where(Section.course_id == major_course.id))).scalars().all()
    gen95_secs = (await session.execute(select(Section).where(Section.course_id == gen_course.id))).scalars().all()
    gen120_secs = (await session.execute(select(Section).where(Section.course_id == gen_over.id))).scalars().all()
    assert sorted((s.population for s in maj_secs), reverse=True) == [32, 32, 31]
    assert [s.population for s in gen95_secs] == [95]
    assert [s.population for s in gen120_secs] == [60, 60]


async def test_subgroups_can_run_concurrently_without_false_conflict(session):
    """دو زیرگروه یک ورودی می‌توانند در یک ساعت کلاس‌های متفاوت یا موازی داشته باشند."""
    from datetime import date
    from app.models import Project, Term, TimeSlot
    from app.models.enums import SemesterType
    from app.services.instance_builder import build_instance
    from app.solver.solve import SolveConfig, solve_lexicographic

    term = Term(code="1405-1", year=1405, semester=SemesterType.FIRST, start_date=date(2026, 9, 23), end_date=date(2027, 1, 20))
    session.add(term)
    await session.flush()
    session.add(Project(id=1, name="آزمون", term_id=term.id))
    session.add(TimeSlot(day_of_week=0, ordinal=0, start_time="08:00", end_time="10:00"))
    await session.commit()

    # فقط ۱ اسلات زمانی و ۲ کلاس ۵۰ نفره و ۲ استاد برای دو درس؛ اگر ۸۰ نفر نشکند یا تداخل کاذب باشد حل نمی‌شود!
    program, course1, groups, t1 = await _seed(session, capacities=[50, 50], populations=[80])
    t2 = Teacher(first_name="سارا", last_name="دوم", name="سارا دوم", code="T2")
    session.add(t2)
    await session.flush()
    session.add(TeacherCourse(project_id=1, teacher_id=t2.id, course_id=course1.id))
    session.add(TeacherAvailability(teacher_id=t2.id, project_id=1, day_of_week=0, start_ordinal=0, end_ordinal=0))
    course1.units = 2
    await session.commit()

    await _link(session, groups, course1, t1)
    assert await generate_sections(session, project_id=1, program_id=program.id) == 2
    secs = (await session.execute(select(Section).order_by(Section.code))).scalars().all()
    secs[1].teacher_id = t2.id
    await session.commit()

    inst = await build_instance(session, 1)
    result = solve_lexicographic(inst, SolveConfig(seconds_per_level=5, total_seconds=10, workers=1))
    assert len(result.placements) == 2
    assert len(result.unassigned) == 0