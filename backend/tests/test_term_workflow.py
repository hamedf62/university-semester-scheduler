"""جریان کاری ترم: مهارت‌های کلاس/گروه، دروس اساتید و دروازهٔ آمادگی."""

import pytest

from app.models.auth import Role, User
from app.services.auth import hash_password


def _term_and_project(client, code="1404-1"):
    term = client.post(
        "/api/terms",
        json={
            "code": code,
            "start_date_jalali": "1404/07/01",
            "end_date_jalali": "1405/02/31",
            "total_weeks": 16,
            "is_active": True,
        },
    )
    assert term.status_code == 201, term.text
    project = client.post(
        "/api/projects", json={"name": f"پروژهٔ {code}", "term_id": term.json()["id"]}
    )
    assert project.status_code == 201, project.text
    return term.json()["id"], project.json()["id"]


def test_declared_windows_only():
    from types import SimpleNamespace as N
    from app.services.instance_builder import _allowed_slots

    slots = [N(id=1, day_of_week=0, ordinal=3), N(id=2, day_of_week=4, ordinal=1),
             N(id=3, day_of_week=4, ordinal=2)]
    windows = [N(day_of_week=0, start_ordinal=3, end_ordinal=3),
               N(day_of_week=4, start_ordinal=1, end_ordinal=1)]
    assert _allowed_slots(slots, [], None) == []
    assert _allowed_slots(slots, windows, None) == [1, 2]
    assert _allowed_slots(slots, windows, {4}) == [2]


def _base(client):
    """دانشکده، رشته، گروه، استاد، درس و کلاس نمونه."""
    faculty = client.post("/api/faculties", json={"name": "علوم انسانی", "code": "HUM"}).json()
    program = client.post(
        "/api/programs",
        json={"name": "مدیریت", "code": "MG", "faculty_id": faculty["id"]},
    ).json()
    group = client.post(
        "/api/groups",
        json={
            "name": "مدیریت ۱۴۰۳",
            "code": "MG-03",
            "program_id": program["id"],
            "entry_year": 1403,
            "current_semester": 3,
            "population": 40,
        },
    ).json()
    teacher = client.post(
        "/api/teachers",
        json={
            "first_name": "زهرا",
            "last_name": "کریمی",
            "code": "110234",
            "national_code": "0012345678",
            "department": "مدیریت",
        },
    ).json()
    course = client.post(
        "/api/courses", json={"name": "اصول بازاریابی", "code": "MG101", "credits": 3}
    ).json()
    room = client.post(
        "/api/classrooms", json={"name": "کلاس ۱۰۱", "code": "R101", "capacity": 50}
    ).json()
    return {
        "faculty": faculty,
        "program": program,
        "group": group,
        "teacher": teacher,
        "course": course,
        "room": room,
    }


async def test_roster_readiness(scheduler_client, session):
    from app.models import CohortCourse, ProjectTeacher, Section, Teacher, TeacherCourse, TimeSlot

    client = scheduler_client
    _, a = _term_and_project(client, 'A')
    _, b = _term_and_project(client, 'B')
    assert client.post(f'/api/projects/{a}/activate').status_code == 200
    data = _base(client)
    tid, cid = data['teacher']['id'], data['course']['id']
    invited = Teacher(name='Invited', code='i')
    stranger = Teacher(name='Stranger', code='s')
    session.add_all([invited, stranger])
    await session.flush()
    session.add_all([ProjectTeacher(project_id=a, teacher_id=invited.id),
                     ProjectTeacher(project_id=b, teacher_id=stranger.id),
                     CohortCourse(project_id=a, group_id=data['group']['id'], teacher_id=tid,
                                  course_id=cid, population=20),
                     TeacherCourse(project_id=a, teacher_id=tid, course_id=cid),
                     TimeSlot(day_of_week=0, ordinal=0, start_time='08:00', end_time='10:00')])
    await session.commit()
    progress = f'/api/progress/{a}'
    report = client.get(progress).json()
    assert {r['id'] for r in report['teachers']} == {tid, invited.id}
    assert client.get(f'/api/projects/{a}/readiness').json()['teachers'] == 2
    windows = [{'day_of_week': 0, 'start_ordinal': 0, 'end_ordinal': 0}]
    assert client.put(f'/api/teachers/{tid}/availability?project_id={a}', json=windows).status_code == 204
    assert not client.get(progress).json()['ready']  # demand but no schedulable sections
    section = Section(project_id=a, course_id=cid, teacher_id=tid, population=20)
    session.add(section)
    await session.commit()
    report = client.get(progress).json()
    assert report['percent'] == 50
    assert report['ready'], report['blockers']
    section.population = 51
    await session.commit()
    assert not client.get(progress).json()['ready']


def test_progress_is_blocked_until_teachers_declare_data(scheduler_client):
    client = scheduler_client
    _, project_id = _term_and_project(client)
    data = _base(client)
    assert client.post(f'/api/projects/{project_id}/teachers', json={
        'teacher_ids': [data['teacher']['id']]}).status_code == 201

    report = client.get(f"/api/progress/{project_id}").json()
    assert report["percent"] == 0.0
    assert report["ready"] is False
    assert report["totals"]["teachers"] == 1
    assert "برنامهٔ حضور ثبت نشده" in report['teachers'][0]['issues']
    assert "درسی اعلام نشده" in report['teachers'][0]['issues']

    client.put(
        f"/api/teachers/{report['teachers'][0]['id']}/availability?project_id={project_id}",
        json=[{"day_of_week": 1, "start_ordinal": 0, "end_ordinal": 4}],
    )
    course_id = client.get("/api/courses").json()["items"][0]["id"]
    teacher_id = report["teachers"][0]["id"]
    assert (
        client.put(
            f"/api/teachers/{teacher_id}/courses?project_id={project_id}",
            json=[course_id],
        ).status_code
        == 204
    )

    report = client.get(f"/api/progress/{project_id}").json()
    assert report["percent"] == 100.0
    assert report["totals"]["with_availability"] == 1
    assert report["totals"]["with_courses"] == 1
    # هنوز گروه‌های درس ترم وارد نشده‌اند، پس دروازه بسته است.
    assert any("هیچ درس یا گروه درسی" in item for item in report["blockers"])


def test_education_creates_valid_room(education_client):
    body = {"code": "E-10", "name": "آموزشی ۱۰", "capacity": 30, "type": "normal"}
    assert education_client.post("/api/classrooms", json=body).status_code == 201
    assert education_client.post("/api/classrooms", json={**body, "code": "BAD", "capacity": 0}).status_code == 422


def test_referenced_room_cannot_be_deleted(scheduler_client):
    client = scheduler_client
    _, project = _term_and_project(client)
    room = client.post("/api/classrooms", json={"code": "A", "name": "A", "capacity": 10}).json()
    url = f"/api/terms/{project}/rooms"
    assert client.put(f"{url}/{room['id']}", json={"is_active": False}).status_code == 204
    assert client.delete(f"/api/classrooms/{room['id']}").status_code == 409
    assert client.get(url).json()[0]["in_term_active"] is False


@pytest.mark.parametrize("role,status", [(Role.DEPARTMENT_HEAD, 403), (Role.DEPARTMENT_EXPERT, 403),
                                         (Role.SCHEDULER, 204), (Role.EDUCATION_ADMIN, 204)])
async def test_term_room_authority(scheduler_client, session, role, status):
    from tests.conftest import login_as
    client = scheduler_client
    _, project = _term_and_project(client)
    room = client.post("/api/classrooms", json={"code": "A", "name": "A", "capacity": 10}).json()
    await login_as(client, session, "tester", role)
    assert client.put(f"/api/terms/{project}/rooms/{room['id']}", json={"is_active": False}).status_code == status


def test_room_can_be_disabled_only_for_one_term(scheduler_client):
    client = scheduler_client
    _, first = _term_and_project(client, "1404-1")
    _, second = _term_and_project(client, "1404-2")
    room = _base(client)["room"]

    listed = client.get(f"/api/terms/{first}/rooms").json()
    assert [row["in_term_active"] for row in listed] == [True]

    assert (
        client.put(
            f"/api/terms/{first}/rooms/{room['id']}",
            json={"is_active": False, "note": "در حال تعمیر"},
        ).status_code
        == 204
    )
    assert client.get(f"/api/terms/{first}/rooms").json()[0]["in_term_active"] is False
    other = client.get(f"/api/terms/{second}/rooms").json()[0]
    assert other["in_term_active"] is True
    assert other["is_active"] is True


async def test_global_archive_wins_over_active_term_state(scheduler_client, session):
    from app.services.term_data import active_classrooms

    client = scheduler_client
    _, project = _term_and_project(client)
    body = {'code': 'A', 'name': 'A', 'capacity': 10}
    room = client.post('/api/classrooms', json=body).json()
    assert client.put(f"/api/terms/{project}/rooms/{room['id']}", json={'is_active': True}).status_code == 204
    assert client.put(f"/api/classrooms/{room['id']}", json={**body, 'is_active': False}).status_code == 200
    assert await active_classrooms(session, project) == []
    assert client.get(f"/api/terms/{project}/rooms").json()[0]['in_term_active'] is False


def test_group_population_is_per_term(scheduler_client):
    client = scheduler_client
    _, project_id = _term_and_project(client)
    group = _base(client)["group"]

    listed = client.get(f"/api/terms/{project_id}/cohorts").json()
    assert listed[0]["population"] == 40
    assert listed[0]["is_overridden"] is False

    assert (
        client.put(
            f"/api/terms/{project_id}/cohorts",
            json={"rows": [{"group_id": group["id"], "population": 55, "note": "ورودی جدید"}]},
        ).status_code
        == 204
    )
    listed = client.get(f"/api/terms/{project_id}/cohorts").json()[0]
    assert listed["population"] == 55
    assert listed["default_population"] == 40
    assert listed["is_overridden"] is True


def test_course_teachers_reflect_in_both_directions(scheduler_client):
    client = scheduler_client
    _, project_id = _term_and_project(client)
    data = _base(client)
    teacher_id = data["teacher"]["id"]
    course_id = data["course"]["id"]

    assert (
        client.put(
            f"/api/terms/{project_id}/courses/{course_id}/teachers",
            json={"teacher_ids": [teacher_id]},
        ).status_code
        == 204
    )
    assert client.get(f"/api/teachers/{teacher_id}/courses?project_id={project_id}").json() == [
        course_id
    ]
    assert client.get(f"/api/teachers/{teacher_id}/courses?project_id=999").json() == []

    overview = client.get(f"/api/teachers/overview?project_id={project_id}").json()
    assert overview[0]["course_ids"] == [course_id]

    # جایگزینی کامل: حذف استاد از درس
    client.put(f"/api/terms/{project_id}/courses/{course_id}/teachers", json={"teacher_ids": []})
    assert client.get(f"/api/teachers/{teacher_id}/courses?project_id={project_id}").json() == []


def test_run_is_rejected_when_data_is_incomplete(scheduler_client):
    client = scheduler_client
    _, project_id = _term_and_project(client)
    _base(client)

    response = client.post(
        "/api/runs",
        json={"project_id": project_id, "seconds_per_level": 1, "total_seconds": 1},
    )
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["blockers"]
    assert "داده‌های این ترم کامل نیست" in detail["message"]


async def test_expert_progress_is_limited_to_own_department(client, session):
    from tests.conftest import login_as

    await login_as(client, session, "manager", Role.SCHEDULER)
    _, project_id = _term_and_project(client)
    data = _base(client)
    other = client.post(
        "/api/teachers",
        json={
            "first_name": "علی",
            "last_name": "رضایی",
            "code": "220145",
            "national_code": "0012345679",
            "department": "حسابداری",
        },
    )
    assert other.status_code == 201, other.text
    assert client.post(f'/api/projects/{project_id}/teachers', json={
        'teacher_ids': [data['teacher']['id'], other.json()['id']]}).status_code == 201

    session.add(
        User(
            username="expert-mg",
            password_hash=hash_password("pass1234"),
            display_name="کارشناس مدیریت",
            role=Role.DEPARTMENT_EXPERT,
            department=data["teacher"]["department"],
        )
    )
    await session.commit()
    login = client.post(
        "/api/auth/login", json={"username": "expert-mg", "password": "pass1234"}
    )
    assert login.status_code == 200, login.text

    report = client.get(f"/api/progress/{project_id}").json()
    assert [row["department"] for row in report["departments"]] == ["مدیریت"]
    assert report["totals"]["teachers"] == 1


@pytest.mark.parametrize("payload", [{"first_name": "بدون", "last_name": "شناسه"}])
def test_teacher_needs_both_identifiers(scheduler_client, payload):
    response = scheduler_client.post("/api/teachers", json=payload)
    assert response.status_code == 422