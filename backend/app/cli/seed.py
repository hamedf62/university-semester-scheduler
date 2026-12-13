"""دادهٔ نمونهٔ کامل. اجرا: python -m app.cli.seed"""

import asyncio
import random
from datetime import date

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select

from app.db import engine, init_db
from app.models import (
    Classroom, Course, Faculty, Program, Project, Section, SectionGroup,
    StudentGroup, Teacher, TeacherAvailability, TeacherCourse, Term, TimeSlot,
)
from app.models.auth import Role, User, UserProgram
from app.models.enums import Degree, RoomType, SemesterType
from app.services.auth import hash_password
from app.services.room_kinds import require_assignable_kind

random.seed(11)

#: گرید واقعی: ۶ بازهٔ ۲ ساعته
SLOT_TIMES = [
    ("08:00", "10:00"), ("10:00", "12:00"), ("12:00", "14:00"),
    ("14:00", "16:00"), ("16:00", "18:00"), ("18:00", "20:00"),
]
WORK_DAYS = range(6)


async def seed() -> None:
    await init_db()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        if (await session.execute(select(Term))).scalars().first():
            print("داده از قبل موجود است.")
            return

        for kind in (RoomType.NORMAL.value, RoomType.COMPUTER_SITE.value):
            await require_assignable_kind(session, kind)
        term = Term(
            code="1404-1", year=1404, semester=SemesterType.FIRST,
            start_date=date(2025, 9, 23), end_date=date(2026, 1, 21), total_weeks=16,
        )
        session.add(term)
        await session.commit()
        await session.refresh(term)

        slots = []
        for day in WORK_DAYS:
            for ordinal, (start, end) in enumerate(SLOT_TIMES):
                slots.append(
                    TimeSlot(day_of_week=day, ordinal=ordinal,
                             start_time=start, end_time=end, weight=4)
                )
        session.add_all(slots)

        faculties = [
            Faculty(name="دانشکده فنی و مهندسی", code="ENG"),
            Faculty(name="دانشکده علوم انسانی", code="HUM"),
        ]
        session.add_all(faculties)
        await session.commit()

        programs = [
            Program(name="مهندسی کامپیوتر", code="CE", faculty_id=faculties[0].id,
                    degree=Degree.BACHELOR),
            Program(name="مهندسی صنایع", code="IE", faculty_id=faculties[0].id,
                    degree=Degree.BACHELOR),
            Program(name="مدیریت صنعتی", code="IM", faculty_id=faculties[1].id,
                    degree=Degree.BACHELOR),
            Program(name="مهندسی کامپیوتر — ارشد", code="CE-M", faculty_id=faculties[0].id,
                    degree=Degree.MASTER),
        ]
        session.add_all(programs)
        await session.commit()

        rooms = []
        for i in range(1, 13):
            rooms.append(Classroom(name=f"{100 + i}", code=f"ENG-{100 + i}",
                                   building="ساختمان فنی", capacity=random.choice([30, 40, 50]),
                                   type=RoomType.NORMAL, faculty_id=faculties[0].id))
        for i in range(1, 7):
            rooms.append(Classroom(name=f"{200 + i}", code=f"HUM-{200 + i}",
                                   building="ساختمان انسانی", capacity=random.choice([25, 30, 45]),
                                   type=RoomType.NORMAL, faculty_id=faculties[1].id))
        for i in range(1, 4):
            rooms.append(Classroom(name=f"آزمایشگاه {i}", code=f"LAB-{i}",
                                   building="ساختمان فنی", capacity=40,
                                   type=RoomType.COMPUTER_SITE, faculty_id=faculties[0].id))
        session.add_all(rooms)

        courses = []
        for program in programs:
            for i in range(1, 9):
                kind = RoomType.NORMAL
                if program.code == "CE" and i % 4 == 0:
                    kind = RoomType.COMPUTER_SITE
                courses.append(
                    Course(code=f"{program.code}{100 + i}",
                           name=f"{program.name} — درس {i}",
                           units=random.choice([1, 2, 2, 3, 3]),
                           required_room_type=kind,
                           min_population=10, max_population=60,
                           faculty_id=program.faculty_id)
                )
        session.add_all(courses)
        await session.commit()

        teachers = []
        for i in range(1, 25):
            teachers.append(
                Teacher(name=f"دکتر نمونه {i}", code=f"T{i:03d}",
                        faculty_id=faculties[0].id if i % 3 else faculties[1].id,
                        max_sessions_per_week=random.choice([12, 16, 20]))
            )
        session.add_all(teachers)
        await session.commit()

        groups = []
        for program in programs:
            for entry in (1402, 1403, 1404):
                groups.append(
                    StudentGroup(
                        name=f"{program.name} {entry}",
                        code=f"{program.code}-{str(entry)[1:]}1",
                        program_id=program.id, entry_year=entry, entry_semester=1,
                        current_semester=min(8, (1404 - entry) * 2 + 1),
                        population=random.randint(24, 42),
                    )
                )
        session.add_all(groups)
        await session.commit()

        project = Project(name="برنامه نیمسال ۱۴۰۴-۱", term_id=term.id,
                          description="داده نمونه")
        session.add(project)
        await session.commit()

        for teacher in teachers:
            for course in random.sample(courses, k=6):
                session.add(
                    TeacherCourse(
                        project_id=project.id, teacher_id=teacher.id, course_id=course.id
                    )
                )
        await session.commit()

        for teacher in teachers:
            style = random.choice(["full", "morning", "evening", "two_days", "three_days"])
            if style == "full":
                windows = [(day, 0, 5) for day in WORK_DAYS]
            elif style == "morning":
                windows = [(day, 0, 3) for day in WORK_DAYS]
            elif style == "evening":
                windows = [(day, 3, 5) for day in WORK_DAYS]
            elif style == "two_days":
                windows = [(d, 0, 5) for d in random.sample(list(WORK_DAYS), 2)]
            else:
                windows = [(d, 0, 5) for d in random.sample(list(WORK_DAYS), 3)]
            for day, start, end in windows:
                session.add(
                    TeacherAvailability(teacher_id=teacher.id, project_id=project.id,
                                        day_of_week=day, start_ordinal=start, end_ordinal=end)
                )
        await session.commit()

        created = 0
        for program in programs:
            # درس‌های هر رشته از کد همان رشته شناسایی می‌شوند (CE101 برای CE)
            program_courses = [c for c in courses if c.code.startswith(program.code)][:8]
            program_groups = [g for g in groups if g.program_id == program.id]
            if not program_groups:
                continue
            for course in program_courses:
                eligible = [t for t in teachers if t.faculty_id == program.faculty_id]
                if not eligible:
                    continue
                # یک گروه درس برای هر ورودی (۴۰۲۱، ۴۰۳۱، ۴۰۴۱) تا کد گروه یکتا باشد
                for index, group in enumerate(program_groups, start=1):
                    teacher = random.choice(eligible)
                    population = group.population
                    cap = max(
                        (r.capacity for r in rooms if r.type == course.required_room_type),
                        default=0,
                    )
                    if population > cap:
                        population = max(1, min(population, cap))
                    section = Section(
                        project_id=project.id, course_id=course.id, teacher_id=teacher.id,
                        code=f"{index:02d}", population=population,
                        required_room_type=course.required_room_type,
                    )
                    session.add(section)
                    await session.flush()
                    session.add(SectionGroup(section_id=section.id, group_id=group.id))
                    created += 1
        await session.commit()

        users = [
            User(username="scheduler", password_hash=hash_password("pass1234"),
                 display_name="مدیر سامانه", role=Role.SCHEDULER),
            User(username="admin", password_hash=hash_password("pass1234"),
                 display_name="مدیر آموزش", role=Role.EDUCATION_ADMIN,
                 faculty_id=faculties[0].id),
            User(username="head", password_hash=hash_password("pass1234"),
                 display_name="مدیر گروه", role=Role.DEPARTMENT_HEAD,
                 faculty_id=faculties[0].id, teacher_id=teachers[0].id),
            User(username="expert", password_hash=hash_password("pass1234"),
                 display_name="کارشناس مدیریت صنعتی", role=Role.DEPARTMENT_EXPERT,
                 faculty_id=faculties[1].id),
            User(username="teacher", password_hash=hash_password("pass1234"),
                 display_name="استاد", role=Role.TEACHER, teacher_id=teachers[1].id),
        ]
        session.add_all(users)
        await session.flush()
        session.add(UserProgram(user_id=users[2].id, program_id=programs[0].id))
        session.add(UserProgram(user_id=users[3].id, program_id=programs[1].id))
        await session.commit()

        print(
            f"seed: {len(courses)} درس, {len(teachers)} استاد, {len(groups)} گروه, "
            f"{len(rooms)} کلاس, {created} بخش"
        )


if __name__ == "__main__":
    asyncio.run(seed())
