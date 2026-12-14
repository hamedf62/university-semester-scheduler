"""هویت استاد: نام و نام خانوادگی، شمارهٔ استادی/کد ملی یکتا و مرز نقش‌ها."""

import zlib

from sqlmodel import func, select

from app.models import Teacher
from app.models.auth import Role
from tests.conftest import login_as


async def test_own_windows_are_project_specific(client, session):
    from app.models import Project
    from tests.test_roles_panel import _world, _user, _login

    *_, project, teacher, other = await _world(session)
    second = Project(term_id=project.term_id, name='B')
    session.add(second)
    await session.commit()
    await _user(session, 'teacher', Role.TEACHER, teacher_id=teacher.id)
    _login(client, 'teacher')
    windows = [{'day_of_week': day, 'start_ordinal': n, 'end_ordinal': n}
               for day, n in ((0, 3), (4, 1))]
    own = f'/api/teachers/{teacher.id}/availability'
    theirs = f'/api/teachers/{other.id}/availability?project_id={project.id}'
    url = f'{own}?project_id={project.id}'
    assert client.put(url, json=windows).status_code == 204
    assert sorted(client.get(url).json(), key=lambda w: w['day_of_week']) == windows
    assert client.get(f'{own}?project_id={second.id}').json() == []
    assert client.put(theirs, json=windows).status_code == 403
    await login_as(client, session, 'manager', Role.SCHEDULER)
    for path in (url, theirs):
        assert client.put(path, json=windows).status_code == 204


def _create(client, **payload):
    """استاد با هویت کامل؛ کد ملی از روی شمارهٔ استادی ساخته می‌شود تا یکتا بماند."""
    code = payload.setdefault("code", "100234")
    payload.setdefault("national_code", f"9{zlib.crc32(code.encode()) % 10**9:09d}")
    return client.post(
        "/api/teachers",
        json={"first_name": "زهرا", "last_name": "کریمی", **payload},
    )


def _project(client) -> int:
    term = client.post(
        "/api/terms",
        json={"code": "1404-1", "start_date_jalali": "1404/07/01",
              "end_date_jalali": "1405/02/31", "total_weeks": 16, "is_active": True},
    )
    assert term.status_code in (201, 409), term.text
    term_id = client.get("/api/terms").json()[0]["id"]
    project = client.post("/api/projects", json={"name": "پروژه", "term_id": term_id})
    assert project.status_code in (201, 409), project.text
    return term_id


def test_create_splits_full_name_when_only_name_given(scheduler_client):
    response = scheduler_client.post(
        "/api/teachers", json={"name": "آخوندزاده دره فاطمه", "code": "900112", "national_code": "9026970769"}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["last_name"] == "آخوندزاده"
    assert body["first_name"] == "دره فاطمه"
    assert body["name"] == "دره فاطمه آخوندزاده"


def test_requires_name_and_last_name(scheduler_client):
    response = scheduler_client.post(
        "/api/teachers", json={"first_name": "زهرا", "last_name": "", "code": "100234", "national_code": "7223521199"}
    )
    assert response.status_code == 422
    assert "نام" in response.json()["detail"]


def test_requires_both_identifiers(scheduler_client):
    missing_both = scheduler_client.post(
        "/api/teachers", json={"first_name": "زهرا", "last_name": "کریمی"}
    )
    assert missing_both.status_code == 422
    assert "کد ملی" in missing_both.json()["detail"]

    code_only = scheduler_client.post(
        "/api/teachers", json={"first_name": "زهرا", "last_name": "کریمی", "code": "424242"}
    )
    assert code_only.status_code == 422
    assert "کد ملی" in code_only.json()["detail"]

    national_only = scheduler_client.post(
        "/api/teachers",
        json={"first_name": "زهرا", "last_name": "کریمی", "national_code": "۰۰۱۲۳۴۵۶۷۸"},
    )
    assert national_only.status_code == 422
    assert "شمارهٔ استادی" in national_only.json()["detail"]


def test_duplicate_code_and_national_code_are_rejected(scheduler_client):
    assert _create(scheduler_client).status_code == 201
    duplicated = _create(scheduler_client, first_name="مریم")
    assert duplicated.status_code == 409
    assert "شمارهٔ استادی" in duplicated.json()["detail"]

    first = scheduler_client.post(
        "/api/teachers",
        json={"first_name": "علی", "last_name": "احمدی", "code": "500001", "national_code": "0012345678"},
    )
    assert first.status_code == 201, first.text
    second = scheduler_client.post(
        "/api/teachers",
        json={"first_name": "سعید", "last_name": "احمدی", "code": "500002", "national_code": "0012345678"},
    )
    assert second.status_code == 409
    assert "کد ملی" in second.json()["detail"]


def test_update_keeps_identity_unique(scheduler_client):
    first = _create(scheduler_client).json()
    second = _create(scheduler_client, first_name="مریم", code="100235").json()
    response = scheduler_client.put(
        f"/api/teachers/{second['id']}",
        json={"first_name": "مریم", "last_name": "کریمی", "code": first["code"], "national_code": "1002350001"},
    )
    assert response.status_code == 409


async def test_expert_and_education_admin_can_create_teachers(scheduler_client, session):
    client = scheduler_client
    assert _create(client, code="A1").status_code == 201

    await login_as(client, session, "expert", Role.DEPARTMENT_EXPERT)
    assert _create(client, code="A2").status_code == 201

    await login_as(client, session, "head", Role.DEPARTMENT_HEAD)
    assert _create(client, code="A3").status_code == 201

    # مدیر آموزش فقط‌خواندنی است.
    await login_as(client, session, "education", Role.EDUCATION_ADMIN)
    assert _create(client, code="A4").status_code == 403


def test_expert_cannot_delete_teacher(expert_client):
    created = _create(expert_client).json()
    assert expert_client.delete(f"/api/teachers/{created['id']}").status_code == 403


def test_overview_reports_courses_and_terms(scheduler_client):
    project_id = _project(scheduler_client)
    teacher = _create(scheduler_client).json()
    course = scheduler_client.post(
        "/api/courses", json={"code": "MGT101", "name": "اصول مدیریت", "units": 2}
    ).json()
    scheduler_client.put(
        f"/api/teachers/{teacher['id']}/courses?project_id={project_id}", json=[course["id"]]
    )
    scheduler_client.put(
        f"/api/teachers/{teacher['id']}/availability?project_id={project_id}",
        json=[{"day_of_week": 2, "start_ordinal": 1, "end_ordinal": 4}],
    )

    rows = scheduler_client.get("/api/teachers/overview").json()
    row = next(item for item in rows if item["id"] == teacher["id"])
    assert row["course_ids"] == [course["id"]]
    assert row["terms"] == 1
    assert row["temporary_code"] is False


def test_temporary_import_code_is_flagged(scheduler_client):
    teacher = _create(scheduler_client, code="T0007").json()
    rows = scheduler_client.get("/api/teachers/overview").json()
    row = next(item for item in rows if item["id"] == teacher["id"])
    assert row["temporary_code"] is True


async def test_overview_default_limit_covers_a_full_golestan_roster(scheduler_client, session):
    """فهرست پیش‌فرض نباید شمار بلند گلستان را بی‌صدا برش دهد.

    گزارش ۱۱۳۱ بیش از ۳٬۰۰۰ استاد دارد و صفحهٔ «اساتید» با سقف پیش‌فرض
    قبلی (۱٬۰۰۰) فقط بخشی را نشان می‌داد؛ کاربر فکر می‌کرد بقیه حذف شده‌اند.
    """
    session.add_all([
        Teacher(first_name=f"ا{i}", last_name=f"ب{i}", name=f"ا{i} ب{i}", code=f"9900{i:04d}")
        for i in range(1200)
    ])
    await session.commit()

    rows = scheduler_client.get("/api/teachers/overview").json()
    total = (
        await session.execute(select(func.count()).select_from(Teacher))
    ).scalar_one()
    assert total > 1000
    assert len(rows) == total


def test_overview_limit_can_be_raised_to_the_whole_roster(scheduler_client):
    assert scheduler_client.get("/api/teachers/overview?limit=20000").status_code == 200
    assert scheduler_client.get("/api/teachers/overview?limit=20001").status_code == 422


def test_delete_blocked_when_teacher_has_sections(scheduler_client):
    project_id = _project(scheduler_client)
    teacher = _create(scheduler_client).json()
    course = scheduler_client.post(
        "/api/courses", json={"code": "MGT102", "name": "بازاریابی", "units": 2}
    ).json()
    scheduler_client.put(
        f"/api/teachers/{teacher['id']}/courses?project_id={project_id}", json=[course["id"]]
    )
    scheduler_client.put(
        f"/api/teachers/{teacher['id']}/availability?project_id={project_id}",
        json=[{"day_of_week": 0, "start_ordinal": 0, "end_ordinal": 3}],
    )
    created = scheduler_client.post(
        f"/api/sections?project_id={project_id}",
        json={"course_id": course["id"], "teacher_id": teacher["id"], "population": 20},
    )
    assert created.status_code == 201, created.text

    blocked = scheduler_client.delete(f"/api/teachers/{teacher['id']}")
    assert blocked.status_code == 409
    assert "استاد" in blocked.json()["detail"]


def test_project_teacher_add_and_remove(scheduler_client):
    teacher = _create(scheduler_client).json()
    term = scheduler_client.post(
        "/api/terms",
        json={"code": "1404-2", "start_date_jalali": "1405/01/15",
              "end_date_jalali": "1405/06/31", "total_weeks": 16, "is_active": True},
    ).json()
    project = scheduler_client.post(
        "/api/projects", json={"name": "نیمسال دوم", "term_id": term["id"]}
    ).json()
    assert scheduler_client.post(
        f"/api/projects/{project['id']}/teachers", json={"teacher_ids": [teacher["id"]]}
    ).status_code == 201
    assert [
        row["id"]
        for row in scheduler_client.get(f"/api/projects/{project['id']}/teachers").json()
    ] == [teacher["id"]]
    assert (
        scheduler_client.delete(
            f"/api/projects/{project['id']}/teachers/{teacher['id']}"
        ).status_code
        == 204
    )


def test_only_scheduler_can_start_run(expert_client):
    payload = {"project_id": 1, "seconds_per_level": 1, "total_seconds": 1}
    assert expert_client.post("/api/runs", json=payload).status_code == 403


def test_expert_cannot_create_project(expert_client):
    assert expert_client.post("/api/projects", json={"name": "x", "term_id": 1}).status_code == 403