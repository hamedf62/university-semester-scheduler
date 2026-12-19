"""ورود گزارش دانشجویان ورودی هر ترم و هر رشته (خروجی گلستان) به پایگاه‌داده.

ساختار ستون‌های فایل اکسل گلستان:
  0 دانشکده | 1 گروه آموزشی | 2 رشته تحصیلی | 3 رشته اصلی | 4 مقطع | 5 دوره | 6 ترم ورود
  13 تعداد کل | 14 تعداد ثبت‌نام شده | 15 ثبت‌نام نشده | 16 در حال ثبت‌نام
  17 مرخصی | 18 سایر | 19 مهمان از دانشگاه | 20 مهمان به دانشگاه | 25 میانگین واحد اخذشده

نکتهٔ کلیدی: نام «گروه آموزشی» برای برخی رشته‌ها در ورودی‌های جدید تغییر کرده است
(مثلاً «حسابداری» از «مدیریت» به «حسابداری» منتقل شده). بنابراین کلید یکتای رشته
`(نام نرمال‌شدهٔ رشته، مقطع)` است و نه `(گروه آموزشی، رشته، مقطع)`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import re

import openpyxl
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Faculty, Program, Project, ProjectCohort, StudentGroup, Term
from app.models.enums import Degree, SemesterType
from app.schemas.policy import PlanningPolicy
from app.services.cohorts import cohort_code, cohort_name, parse_term_code, semester_number
from app.services.import_offerings import normalise

_DEGREE_MAP: dict[str, tuple[Degree, int, str]] = {
    "کاردانی پیوسته": (Degree.ASSOCIATE, 4, "کاردانی پیوسته"),
    "کاردانی": (Degree.ASSOCIATE, 4, "کاردانی"),
    "کارشناسی ناپیوسته": (Degree.BACHELOR, 4, "کارشناسی ناپیوسته"),
    "کارشناسی": (Degree.BACHELOR, 8, "کارشناسی"),
    "کارشناسی ارشد": (Degree.MASTER, 4, "کارشناسی ارشد"),
    "دکترا": (Degree.PHD, 8, "دکتری"),
    "دکتری": (Degree.PHD, 8, "دکتری"),
}

_DEGREE_SUFFIX: dict[Degree, str] = {
    Degree.ASSOCIATE: "کاردانی",
    Degree.BACHELOR: "کارشناسی",
    Degree.MASTER: "ارشد",
    Degree.PHD: "دکتری",
}


def _clean_text(value: object) -> str:
    text = normalise(str(value or "")).strip()
    text = re.sub(r"\s*_\s*", " _ ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def _safe_int(value: object) -> int:
    if value is None or value == "":
        return 0
    return int(round(float(value)))


def _safe_float(value: object) -> float:
    if value is None or value == "":
        return 0.0
    return float(value)


def _program_display_name(raw_program: str, degree_label: str, degree: Degree) -> str:
    if degree_label == "کارشناسی ناپیوسته":
        return f"{raw_program} (ناپیوسته)"
    if degree_label == "کاردانی پیوسته":
        return f"{raw_program} (کاردانی)"
    if degree == Degree.BACHELOR:
        return raw_program
    return f"{raw_program} — {_DEGREE_SUFFIX[degree]}"


def _program_code(index: int, degree: Degree, degree_label: str) -> str:
    tag = {
        Degree.ASSOCIATE: "A",
        Degree.BACHELOR: "BN" if degree_label == "کارشناسی ناپیوسته" else "B",
        Degree.MASTER: "M",
        Degree.PHD: "P",
    }[degree]
    return f"HUM-{tag}{index:02d}"


@dataclass
class CohortAggregate:
    faculty: str
    program: str
    degree_label: str
    degree: Degree
    duration_semesters: int
    entry_term_code: str
    entry_year: int
    entry_semester: int
    total: int = 0
    registered: int = 0
    unregistered: int = 0
    registering: int = 0
    leave: int = 0
    other: int = 0
    guest_from: int = 0
    guest_to: int = 0
    unit_sum: float = 0.0
    unit_weight: int = 0
    departments: set[str] = field(default_factory=set)
    rows_count: int = 0

    @property
    def avg_units(self) -> float:
        return round(self.unit_sum / self.unit_weight, 2) if self.unit_weight > 0 else 0.0


def parse_cohort_excel(path: str | Path) -> list[CohortAggregate]:
    """فایل اکسل گزارش دانشجویان ورودی را خوانده و در سطح (رشته، مقطع، ترم ورود) تجمیع می‌کند."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if len(rows) < 2:
        return []

    buckets: dict[tuple[str, str, str], CohortAggregate] = {}
    for row in rows[1:]:
        if not row or row[0] is None:
            continue
        faculty = _clean_text(row[0])
        department = _clean_text(row[1])
        program = _clean_text(row[2])
        degree_label = _clean_text(row[4])
        term_raw = str(row[6] or "").strip()
        if not program or not term_raw:
            continue

        degree, duration, norm_label = _DEGREE_MAP.get(
            degree_label, (Degree.BACHELOR, 8, degree_label or "کارشناسی")
        )
        entry_year, entry_semester = parse_term_code(term_raw)
        key = (program, norm_label, cohort_code(entry_year, entry_semester))

        agg = buckets.get(key)
        if agg is None:
            agg = CohortAggregate(
                faculty=faculty,
                program=program,
                degree_label=norm_label,
                degree=degree,
                duration_semesters=duration,
                entry_term_code=cohort_code(entry_year, entry_semester),
                entry_year=entry_year,
                entry_semester=entry_semester,
            )
            buckets[key] = agg

        total = _safe_int(row[13] if len(row) > 13 else 0)
        registered = _safe_int(row[14] if len(row) > 14 else 0)
        unregistered = _safe_int(row[15] if len(row) > 15 else 0)
        registering = _safe_int(row[16] if len(row) > 16 else 0)
        leave = _safe_int(row[17] if len(row) > 17 else 0)
        other = _safe_int(row[18] if len(row) > 18 else 0)
        guest_from = _safe_int(row[19] if len(row) > 19 else 0)
        guest_to = _safe_int(row[20] if len(row) > 20 else 0)
        avg_units = _safe_float(row[25] if len(row) > 25 else 0)

        agg.total += total
        agg.registered += registered
        agg.unregistered += unregistered
        agg.registering += registering
        agg.leave += leave
        agg.other += other
        agg.guest_from += guest_from
        agg.guest_to += guest_to
        if department:
            agg.departments.add(department)
        if avg_units > 0 and total > 0:
            agg.unit_sum += avg_units * total
            agg.unit_weight += total
        agg.rows_count += 1

    return sorted(
        buckets.values(),
        key=lambda a: (a.program, a.degree_label, a.entry_year, a.entry_semester),
    )


def _cohort_note(agg: CohortAggregate, min_population: int) -> str:
    parts = [f"گروه: {'/'.join(sorted(agg.departments))}"] if agg.departments else []
    parts.append(f"کل: {agg.total}، ثبت‌نام‌شده: {agg.registered}")
    if agg.unregistered:
        parts.append(f"ثبت‌نام‌نشده: {agg.unregistered}")
    if agg.leave:
        parts.append(f"مرخصی: {agg.leave}")
    if agg.other:
        parts.append(f"سایر: {agg.other}")
    parts.append(f"میانگین واحد: {agg.avg_units}")
    if agg.registered < min_population:
        parts.append(f"نیازمند تلفیق (زیر {min_population} نفر)")
    if agg.avg_units == 0 and agg.degree in (Degree.MASTER, Degree.PHD):
        parts.append("پژوهشی/پایان‌نامه (میانگین واحد ۰)")
    return " | ".join(parts)[:200]


async def import_cohorts_from_excel(
    session: AsyncSession,
    path: str | Path,
    *,
    faculty_name: str = "دانشکده علوم انسانی",
    faculty_code: str = "HUM",
    target_year: int = 1405,
    target_semester: int = 1,
    min_cohort_population: int = 10,
    dry_run: bool = False,
) -> dict:
    """رشته‌ها، گروه‌های ورودی و جمعیت ترمی را از اکسل گلستان وارد پایگاه‌داده می‌کند."""
    cohorts = parse_cohort_excel(path)
    if not cohorts:
        return {"rows": 0, "programs_created": 0, "cohorts_upserted": 0}

    # ۱) دانشکده
    faculty = (
        await session.execute(select(Faculty).where(Faculty.code == faculty_code))
    ).scalars().first()
    if faculty is None and not dry_run:
        faculty = Faculty(name=faculty_name, code=faculty_code)
        session.add(faculty)
        await session.flush()

    # ۲) ترم و پروژهٔ برنامه‌ریزی هدف
    term_code = f"{target_year}-{target_semester}"
    term = (await session.execute(select(Term).where(Term.code == term_code))).scalars().first()
    if term is None and not dry_run:
        # تاریخ تقریبی شروع/پایان نیمسال اول (مهر–بهمن) یا دوم (بهمن–تیر)
        start_d = date(target_year + 621, 9, 23) if target_semester == 1 else date(target_year + 622, 2, 1)
        end_d = date(target_year + 622, 1, 20) if target_semester == 1 else date(target_year + 622, 6, 20)
        term = Term(
            code=term_code,
            year=target_year,
            semester=SemesterType(target_semester),
            start_date=start_d,
            end_date=end_d,
            total_weeks=16,
            is_active=True,
        )
        session.add(term)
        await session.flush()

    project_name = f"برنامه نیمسال {term_code} — {faculty_name}"
    project = None
    if term is not None and faculty is not None:
        project = (
            await session.execute(
                select(Project).where(
                    Project.term_id == term.id, Project.faculty_id == faculty.id
                )
            )
        ).scalars().first()
    if project is None and not dry_run:
        policy = PlanningPolicy(min_cohort_population=min_cohort_population)
        project = Project(
            name=project_name,
            term_id=term.id,
            faculty_id=faculty.id,
            description=f"ایجادشده از گزارش دانشجویان ورودی {faculty_name}",
            is_active=True,
            policy_json=policy.model_dump_json(),
        )
        session.add(project)
        await session.flush()

    # ۳) رشته‌ها (تجمیع‌شده بر اساس نام رشته و مقطع)
    by_program: dict[tuple[str, Degree, str], list[CohortAggregate]] = defaultdict(list)
    for agg in cohorts:
        by_program[(agg.program, agg.degree, agg.degree_label)].append(agg)

    existing_programs = list(
        (await session.execute(select(Program).where(Program.faculty_id == (faculty.id if faculty else -1))))
        .scalars()
        .all()
    )
    prog_lookup: dict[tuple[str, Degree], Program] = {
        (_clean_text(p.name), p.degree): p for p in existing_programs
    }

    programs_created = 0
    programs_reused = 0
    cohorts_upserted = 0
    skipped_zero = 0
    small_cohorts = 0
    thesis_stage_cohorts = 0
    total_registered = 0
    total_students = 0

    for idx, ((raw_prog, degree, degree_label), prog_cohorts) in enumerate(
        sorted(by_program.items(), key=lambda x: (x[0][0], x[0][2])), start=1
    ):
        display_name = _program_display_name(raw_prog, degree_label, degree)
        lookup_key = (_clean_text(display_name), degree)
        program = prog_lookup.get(lookup_key)
        if program is None and degree == Degree.BACHELOR and degree_label == "کارشناسی":
            program = prog_lookup.get((_clean_text(raw_prog), degree))

        if program is None:
            programs_created += 1
            if not dry_run:
                program = Program(
                    name=display_name,
                    code=_program_code(idx, degree, degree_label),
                    faculty_id=faculty.id,
                    degree=degree,
                    duration_semesters=prog_cohorts[0].duration_semesters,
                )
                session.add(program)
                await session.flush()
                prog_lookup[lookup_key] = program
        else:
            programs_reused += 1

        for agg in prog_cohorts:
            total_students += agg.total
            total_registered += agg.registered
            if agg.registered <= 0:
                skipped_zero += 1
                continue

            if agg.registered < min_cohort_population:
                small_cohorts += 1
            if agg.avg_units == 0 and agg.degree in (Degree.MASTER, Degree.PHD):
                thesis_stage_cohorts += 1

            cohorts_upserted += 1
            if dry_run:
                continue

            code = agg.entry_term_code
            group = (
                await session.execute(
                    select(StudentGroup).where(
                        StudentGroup.program_id == program.id, StudentGroup.code == code
                    )
                )
            ).scalars().first()
            cur_sem = semester_number(agg.entry_year, agg.entry_semester, target_year, target_semester)
            if group is None:
                group = StudentGroup(
                    name=cohort_name(display_name, agg.entry_year, agg.entry_semester),
                    code=code,
                    program_id=program.id,
                    entry_year=agg.entry_year,
                    entry_semester=agg.entry_semester,
                    current_semester=cur_sem,
                    population=agg.registered,
                )
                session.add(group)
                await session.flush()
            else:
                group.population = agg.registered
                group.current_semester = cur_sem
                session.add(group)

            note = _cohort_note(agg, min_cohort_population)
            pc = await session.get(ProjectCohort, (project.id, group.id))
            if pc is None:
                session.add(
                    ProjectCohort(
                        project_id=project.id,
                        group_id=group.id,
                        population=agg.registered,
                        note=note,
                    )
                )
            else:
                pc.population = agg.registered
                pc.note = note
                session.add(pc)

    if not dry_run:
        await session.commit()

    return {
        "dry_run": dry_run,
        "faculty": faculty_name,
        "term_code": term_code,
        "project_id": project.id if project else None,
        "project_name": project_name,
        "total_cohorts_in_file": len(cohorts),
        "programs_created": programs_created,
        "programs_reused": programs_reused,
        "active_cohorts_upserted": cohorts_upserted,
        "skipped_zero_registered": skipped_zero,
        "small_cohorts_under_threshold": small_cohorts,
        "thesis_stage_cohorts": thesis_stage_cohorts,
        "min_cohort_population": min_cohort_population,
        "total_students": total_students,
        "total_registered": total_registered,
    }
