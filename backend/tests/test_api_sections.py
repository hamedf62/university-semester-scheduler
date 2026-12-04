def _bootstrap(client):
    faculty = client.post("/api/faculties", json={"name": "فنی", "code": "ENG"}).json()
    program = client.post(
        "/api/programs", json={"name": "کامپیوتر", "code": "CE", "faculty_id": faculty["id"]}
    ).json()
    term = client.post(
        "/api/terms",
        json={"code": "1404-1", "start_date_jalali": "1404/07/01",
              "end_date_jalali": "1405/02/31", "total_weeks": 16, "is_active": True},
    ).json()
    project = client.post("/api/projects", json={"name": "پروژه", "term_id": term["id"]}).json()
    group = client.post(
        "/api/groups",
        json={"name": "کامپیوتر ۱۴۰۳", "code": "CE-1403", "program_id": program["id"],
              "entry_year": 1403, "population": 30},
    ).json()
    course = client.post(
        "/api/courses", json={"code": "CE101", "name": "برنامه‌نویسی", "units": 2}
    ).json()
    teacher = client.post(
        "/api/teachers", json={"first_name": "دکتر", "last_name": "الف", "code": "T1", "national_code": "4697734619"}
    ).json()
    client.put(f"/api/teachers/{teacher['id']}/courses?project_id=1", json=[course["id"]])
    client.post("/api/classrooms", json={"name": "کلاس ۱۰۱", "code": "R101", "capacity": 40})
    slots = [
        {"day_of_week": 0, "ordinal": o, "start_time": f"{8 + 2 * o}:00",
         "end_time": f"{10 + 2 * o}:00", "weight": 4}
        for o in range(6)
    ]
    client.put("/api/timeslots", json=slots)
    client.put(
        f"/api/teachers/{teacher['id']}/availability?project_id={project['id']}",
        json=[{"day_of_week": 0, "start_ordinal": 0, "end_ordinal": 5}],
    )
    section = client.post(
        f"/api/sections?project_id={project['id']}",
        json={"course_id": course["id"], "teacher_id": teacher["id"], "code": "01",
              "population": 30, "group_ids": [group["id"]]},
    )
    assert section.status_code == 201, section.text
    return {
        "project": project, "course": course, "teacher": teacher,
        "group": group, "section": section.json(), "program": program,
    }


def test_section_crud(scheduler_client):
    client = scheduler_client
    data = _bootstrap(client)
    listed = client.get(f"/api/sections?project_id={data['project']['id']}").json()
    assert len(listed) == 1
    assert listed[0]["group_ids"] == [data["group"]["id"]]
    assert listed[0]["teacher_id"] == data["teacher"]["id"]

    updated = client.put(
        f"/api/sections/{data['section']['id']}",
        json={"course_id": data["course"]["id"], "teacher_id": data["teacher"]["id"],
              "code": "02", "population": 25, "group_ids": [data["group"]["id"]]},
    )
    assert updated.status_code == 200
    assert updated.json()["code"] == "02"

    assert client.delete(f"/api/sections/{data['section']['id']}").status_code == 204
    assert client.get(f"/api/sections?project_id={data['project']['id']}").json() == []


def test_section_requires_teacher(scheduler_client):
    client = scheduler_client
    data = _bootstrap(client)
    response = client.post(
        f"/api/sections?project_id={data['project']['id']}",
        json={"course_id": data["course"]["id"], "code": "03",
              "population": 30, "group_ids": [data["group"]["id"]]},
    )
    assert response.status_code == 422


def test_section_rejects_unqualified_teacher(scheduler_client):
    client = scheduler_client
    data = _bootstrap(client)
    other_course = client.post(
        "/api/courses", json={"code": "CE202", "name": "شبکه", "units": 2}
    ).json()
    response = client.post(
        f"/api/sections?project_id={data['project']['id']}",
        json={"course_id": other_course["id"], "teacher_id": data["teacher"]["id"],
              "code": "01", "population": 30, "group_ids": [data["group"]["id"]]},
    )
    assert response.status_code == 422
    assert "تعریف نشده" in response.json()["detail"]


def test_precheck_clean(scheduler_client):
    client = scheduler_client
    data = _bootstrap(client)
    problems = client.get(f"/api/projects/{data['project']['id']}/precheck").json()
    blocking = [p for p in problems if p["severity"] == "blocking"]
    assert blocking == [], blocking


async def test_precheck_flags_missing_teacher_hours(scheduler_client, session):
    """استاد بدون ساعت حضور، مانع برنامه‌ریزی است."""
    from sqlmodel import delete

    from app.models import TeacherAvailability

    client = scheduler_client
    data = _bootstrap(client)

    # ساعات حضور را مستقیم از دیتابیس پاک می‌کنیم؛ API مسیر حذف ندارد.
    await session.execute(delete(TeacherAvailability))
    await session.commit()

    problems = client.get(f"/api/projects/{data['project']['id']}/precheck").json()
    assert "no_teacher_hours" in {p["code"] for p in problems}


def test_expert_cohort_courses_and_section_generation(scheduler_client):
    client = scheduler_client
    data = _bootstrap(client)
    project_id = data["project"]["id"]
    program_id = data["program"]["id"]

    body = {
        "project_id": project_id,
        "program_id": program_id,
        "rows": [
            {"group_id": data["group"]["id"], "course_id": data["course"]["id"],
             "teacher_id": data["teacher"]["id"], "population": 30}
        ],
    }
    saved = client.put("/api/expert/cohort-courses", json=body)
    assert saved.status_code == 200, saved.text

    listed = client.get(
        f"/api/expert/cohort-courses?project_id={project_id}&program_id={program_id}"
    ).json()
    assert len(listed) == 1
    assert listed[0]["population"] == 30
    assert listed[0]["teacher_id"] == data["teacher"]["id"]

    body["rows"][0]["teacher_id"] = 999
    rejected = client.put("/api/expert/cohort-courses", json=body)
    assert rejected.status_code == 422