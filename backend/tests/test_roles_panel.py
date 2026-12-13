"""دسترسی نقش‌ها: پنل مدیریت، دروس ترم، حضور اساتید."""

import pytest
from fastapi.testclient import TestClient

from app.models import Course, CurriculumEntry, Faculty, Program, Project, Teacher, Term
from app.models.auth import Role, User, UserProgram
from app.services.auth import hash_password
from tests.conftest import login_as


async def _world(session):
    from datetime import date

    faculty = Faculty(name="ف", code="F")
    session.add(faculty)
    await session.flush()
    p1 = Program(name="کامپیوتر", code="CE", faculty_id=faculty.id)
    p2 = Program(name="برق", code="EE", faculty_id=faculty.id)
    session.add_all([p1, p2])
    await session.flush()
    c1 = Course(code="C1", name="الگوریتم", department="کامپیوتر")
    c2 = Course(code="C2", name="مدار", department="برق")
    session.add_all([c1, c2])
    await session.flush()
    session.add_all(
        [
            CurriculumEntry(program_id=p1.id, course_id=c1.id, semester_no=1),
            CurriculumEntry(program_id=p2.id, course_id=c2.id, semester_no=1),
        ]
    )
    term = Term(code="T1", year=1405, start_date=date(2026, 1, 1), end_date=date(2026, 5, 1))
    session.add(term)
    await session.flush()
    project = Project(name="ترم ۱", term_id=term.id)
    t_ce = Teacher(first_name="الف", last_name="ب", name="الف ب", code="T-1", department="کامپیوتر")
    t_ee = Teacher(first_name="ج", last_name="د", name="ج د", code="T-2", department="برق")
    session.add_all([project, t_ce, t_ee])
    await session.commit()
    return p1, p2, c1, c2, project, t_ce, t_ee


async def _user(session, username, role, programs=(), teacher_id=None):
    user = User(
        username=username,
        password_hash=hash_password("pass1234"),
        display_name=username,
        role=role,
        teacher_id=teacher_id,
    )
    session.add(user)
    await session.flush()
    for program in programs:
        session.add(UserProgram(user_id=user.id, program_id=program.id))
    await session.commit()


def _login(client: TestClient, username: str):
    client.post("/api/auth/logout")
    assert client.post(
        "/api/auth/login", json={"username": username, "password": "pass1234"}
    ).status_code == 200


async def test_unauthenticated_reads_are_blocked(client):
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/courses").status_code == 401


async def test_offerings_show_only_own_program_courses(client, session):
    p1, p2, c1, c2, project, *_ = await _world(session)
    await _user(session, "head", Role.DEPARTMENT_HEAD, [p1])
    _login(client, "head")
    rows = client.get(f"/api/admin/terms/{project.id}/offerings").json()
    assert [r["course_id"] for r in rows] == [c1.id]

    assert client.put(
        f"/api/admin/terms/{project.id}/offerings", json={"course_ids": [c1.id]}
    ).status_code == 200
    # درس رشتهٔ دیگر ⇒ ۴۰۳
    assert client.put(
        f"/api/admin/terms/{project.id}/offerings", json={"course_ids": [c2.id]}
    ).status_code == 403
    assert client.get(f"/api/admin/terms/{project.id}/offerings?program_id={p2.id}").status_code == 403


async def test_offerings_are_per_term_and_do_not_clobber_other_programs(client, session):
    p1, p2, c1, c2, project, *_ = await _world(session)
    await _user(session, "a", Role.DEPARTMENT_EXPERT, [p1])
    await _user(session, "b", Role.DEPARTMENT_EXPERT, [p2])
    _login(client, "a")
    client.put(f"/api/admin/terms/{project.id}/offerings", json={"course_ids": [c1.id]})
    _login(client, "b")
    client.put(f"/api/admin/terms/{project.id}/offerings", json={"course_ids": [c2.id]})
    _login(client, "a")
    rows = client.get(f"/api/admin/terms/{project.id}/offerings").json()
    assert [r["selected"] for r in rows] == [True]


async def test_offering_kind_scoped_and_persistent(client, session):
    p1, p2, c1, c2, project, *_ = await _world(session)
    other = Project(name='B', term_id=project.term_id)
    session.add_all([other, CurriculumEntry(program_id=p2.id, course_id=c1.id, semester_no=1)])
    await session.commit()
    await _user(session, 'one', Role.DEPARTMENT_EXPERT, [p1])
    await _user(session, 'two', Role.DEPARTMENT_HEAD, [p2])
    _login(client, 'one')
    a = f'/api/admin/terms/{project.id}/offerings'
    b = f'/api/admin/terms/{other.id}/offerings'
    route = f'{a}/{c1.id}/room-kind'
    gym = {'required_room_type': 'gym'}
    assert client.put(route, json=gym).status_code == 404
    for path in (a, b):
        assert client.put(path, json={'course_ids': [c1.id]}).status_code == 200
    assert client.put(route, json=gym).status_code == 204
    assert client.put(a, json={'course_ids': [c1.id]}).status_code == 200
    assert client.get(a).json()[0]['required_room_type'] == 'gym'
    assert client.get(a).json()[0]['base_room_type'] == 'normal'
    assert client.get(b).json()[0]['required_room_type'] is None
    assert client.put(route, json={'required_room_type': 'unknown'}).status_code == 422
    assert client.put(route, json={}).status_code == 422
    assert client.put(f'{a}/{c2.id}/room-kind', json=gym).status_code == 403
    _login(client, 'two')
    rows = client.get(a).json()
    assert next(r for r in rows if r['course_id'] == c1.id)['required_room_type'] == 'gym'
    assert client.put(route, json={'required_room_type': None}).status_code == 204
    assert next(r for r in client.get(a).json() if r['course_id'] == c1.id)['required_room_type'] is None


async def test_education_admin_and_teacher_cannot_choose_offerings(client, session):
    *_, project, _t1, _t2 = await _world(session)
    await _user(session, "edu", Role.EDUCATION_ADMIN)
    await _user(session, "tch", Role.TEACHER)
    for name in ("edu", "tch"):
        _login(client, name)
        assert client.get(f"/api/admin/terms/{project.id}/offerings").status_code == 403


async def test_teacher_edits_only_own_availability(client, session):
    *_, project, t_ce, t_ee = await _world(session)
    await _user(session, "tch", Role.TEACHER, teacher_id=t_ce.id)
    _login(client, "tch")
    windows = [{"day_of_week": 0, "start_ordinal": 0, "end_ordinal": 1}]
    own = client.put(f"/api/teachers/{t_ce.id}/availability?project_id={project.id}", json=windows)
    assert own.status_code == 204
    other = client.put(f"/api/teachers/{t_ee.id}/availability?project_id={project.id}", json=windows)
    assert other.status_code == 403
    assert client.post("/api/runs", json={"project_id": project.id}).status_code == 403


async def test_expert_completes_availability_for_own_program_teachers_only(client, session):
    p1, _p2, *_rest = await _world(session)
    project, t_ce, t_ee = _rest[-3:]
    await _user(session, "exp", Role.DEPARTMENT_EXPERT, [p1])
    _login(client, "exp")
    windows = [{"day_of_week": 1, "start_ordinal": 1, "end_ordinal": 3}]
    assert client.put(
        f"/api/teachers/{t_ce.id}/availability?project_id={project.id}", json=windows
    ).status_code == 204
    assert client.put(
        f"/api/teachers/{t_ee.id}/availability?project_id={project.id}", json=windows
    ).status_code == 403


@pytest.mark.parametrize("role", [Role.EDUCATION_ADMIN, Role.DEPARTMENT_HEAD, Role.DEPARTMENT_EXPERT])
async def test_only_system_admin_can_run_optimizer(client, session, role):
    *_, project, _a, _b = await _world(session)
    await _user(session, "u", role)
    _login(client, "u")
    assert client.post("/api/runs", json={"project_id": project.id}).status_code == 403


async def test_system_admin_manages_users_and_links(client, session):
    *_, project, t_ce, _t = await _world(session)
    await login_as(client, session, "root", Role.SCHEDULER)
    created = client.post(
        "/api/admin/users",
        json={
            "username": "dr", "password": "secret12", "display_name": "دکتر",
            "role": "department_head", "teacher_id": t_ce.id, "program_ids": [],
        },
    )
    assert created.status_code == 201, created.text
    uid = created.json()["id"]
    assert created.json()["teacher_name"] == "الف ب"
    upd = client.put(f"/api/admin/users/{uid}", json={"is_active": False})
    assert upd.json()["is_active"] is False
    # مدیر نمی‌تواند خودش را غیرفعال کند
    me = client.get("/api/auth/me").json()["id"]
    assert client.put(f"/api/admin/users/{me}", json={"is_active": False}).status_code == 422
    # غیرمدیر به پنل دسترسی ندارد
    await _user(session, "h", Role.DEPARTMENT_HEAD)
    _login(client, "h")
    assert client.get("/api/admin/users").status_code == 403


async def test_manageable_teachers_follow_scope(client, session):
    p1, _p2, *_rest = await _world(session)
    t_ce, t_ee = _rest[-2:]
    await _user(session, "exp", Role.DEPARTMENT_EXPERT, [p1])
    await _user(session, "tch", Role.TEACHER, teacher_id=t_ee.id)
    _login(client, "exp")
    assert [t["id"] for t in client.get("/api/admin/manageable-teachers").json()] == [t_ce.id]
    _login(client, "tch")
    assert [t["id"] for t in client.get("/api/admin/manageable-teachers").json()] == [t_ee.id]
