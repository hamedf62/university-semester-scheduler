"""تست‌های ورود گزارش دانشجویان ورودی، یکتایی کد در سطح رشته، و حد نصاب تلفیق."""

from pathlib import Path

import openpyxl
from sqlmodel import select

from app.models import Faculty, Program, Project, ProjectCohort, StudentGroup
from app.models.enums import Degree
from app.services.cohorts import needs_merge, parse_term_code, semester_number
from app.services.import_cohorts_excel import import_cohorts_from_excel
from app.services.sections_from_cohorts import small_cohorts_report
from tests.test_term_workflow import _term_and_project


def test_parse_term_code_and_semester_number():
    assert parse_term_code("4051") == (1405, 1)
    assert parse_term_code("4042") == (1404, 2)
    assert parse_term_code("3991") == (1399, 1)
    assert parse_term_code("1405-1") == (1405, 1)
    assert semester_number(1405, 1, 1405, 1) == 1
    assert semester_number(1404, 2, 1405, 1) == 2
    assert semester_number(1404, 1, 1405, 1) == 3
    assert semester_number(1403, 1, 1405, 1) == 5
    assert needs_merge(9, 10) is True
    assert needs_merge(10, 10) is False
    assert needs_merge(0, 10) is False


def test_same_cohort_code_allowed_across_programs(scheduler_client):
    client = scheduler_client
    faculty = client.post("/api/faculties", json={"name": "علوم انسانی", "code": "HUM"}).json()
    p1 = client.post(
        "/api/programs", json={"name": "حسابداری", "code": "ACC", "faculty_id": faculty["id"]}
    ).json()
    p2 = client.post(
        "/api/programs", json={"name": "مدیریت مالی", "code": "FIN", "faculty_id": faculty["id"]}
    ).json()

    r1 = client.put(
        "/api/cohorts/bulk",
        json={"program_id": p1["id"], "rows": [{"entry_year": 1404, "entry_semester": 1, "population": 25}]},
    )
    r2 = client.put(
        "/api/cohorts/bulk",
        json={"program_id": p2["id"], "rows": [{"entry_year": 1404, "entry_semester": 1, "population": 7}]},
    )
    assert r1.status_code == 200, r1.text
    assert r2.status_code == 200, r2.text
    assert r1.json()[0]["code"] == "4041"
    assert r2.json()[0]["code"] == "4041"

    _, project_id = _term_and_project(client, "C")

    cohorts = client.get(f"/api/terms/{project_id}/cohorts").json()
    by_prog = {c["program_id"]: c for c in cohorts}
    assert by_prog[p1["id"]]["needs_merge"] is False
    assert by_prog[p2["id"]]["needs_merge"] is True
    assert by_prog[p2["id"]]["merge_threshold"] == 10

    candidates = client.get(f"/api/terms/{project_id}/cohorts/merge-candidates").json()
    assert candidates["count"] == 1
    assert candidates["items"][0]["program_id"] == p2["id"]
    assert candidates["items"][0]["deficit"] == 3


def _build_sample_workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    header = [""] * 26
    header[0], header[1], header[2], header[4], header[6] = (
        "دانشكده",
        "گروه آموزشي",
        "رشته تحصيلي",
        "مقطع",
        "ترم ورود",
    )
    header[13], header[14], header[25] = "تعداد كل", "تعداد ثبت نام شده", "ميانگين واحد اخذشده"
    ws.append(header)

    def make_row(dept, prog, deg, term, total, reg, avg_units):
        r = [0] * 26
        r[0] = "علوم انساني يزد"
        r[1] = dept
        r[2] = prog
        r[3] = prog
        r[4] = deg
        r[5] = "روزانه"
        r[6] = term
        r[13] = total
        r[14] = reg
        r[15] = max(0, total - reg)
        r[25] = avg_units
        return r

    # همان رشته حسابداری در دو گروه آموزشی قدیمی و جدید نباید دو بار ساخته شود
    ws.append(make_row("مديريت", "حسابداري", "كارشناسي", 4041, 20, 18, 18))
    ws.append(make_row("حسابداري", "حسابداري", "كارشناسي", 4041, 5, 5, 16))
    # ورودی کم‌جمعیت (زیر ۱۰ نفر)
    ws.append(make_row("مديريت", "مديريت صنعتي", "كارشناسي", 4031, 8, 6, 17))
    # ورودی بدون ثبت‌نام‌کننده (باید رد شود)
    ws.append(make_row("مديريت", "مديريت صنعتي", "كارشناسي", 4002, 2, 0, 0))
    # ورودی ارشد پژوهشی (میانگین واحد ۰)
    ws.append(make_row("حسابداري", "حسابداري", "كارشناسي ارشد", 4031, 4, 4, 0))
    wb.save(path)


async def test_import_cohorts_excel_is_idempotent_and_merges_departments(session, tmp_path):
    xlsx = tmp_path / "cohorts.xlsx"
    _build_sample_workbook(xlsx)

    first = await import_cohorts_from_excel(session, xlsx, target_year=1405, target_semester=1)
    assert first["programs_created"] == 3  # حسابداری کارشناسی، مدیریت صنعتی کارشناسی، حسابداری ارشد
    assert first["active_cohorts_upserted"] == 3
    assert first["skipped_zero_registered"] == 1
    assert first["small_cohorts_under_threshold"] == 2
    assert first["thesis_stage_cohorts"] == 1
    assert first["total_registered"] == 33

    second = await import_cohorts_from_excel(session, xlsx, target_year=1405, target_semester=1)
    assert second["programs_created"] == 0
    assert second["programs_reused"] == 3

    programs = (await session.execute(select(Program))).scalars().all()
    assert len(programs) == 3
    acc_bachelor = next(p for p in programs if p.name == "حسابداری" and p.degree == Degree.BACHELOR)
    groups = (
        await session.execute(select(StudentGroup).where(StudentGroup.program_id == acc_bachelor.id))
    ).scalars().all()
    assert len(groups) == 1
    assert groups[0].population == 23

    project = (await session.execute(select(Project))).scalars().first()
    report = await small_cohorts_report(session, project.id)
    assert report["count"] == 2
    assert all("نیازمند تلفیق" in item["note"] for item in report["items"])
