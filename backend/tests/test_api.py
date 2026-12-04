def test_term_round_trip_in_jalali(scheduler_client):
    client = scheduler_client
    payload = {
        "code": "1404-1",
        "start_date_jalali": "1404/07/01",
        "end_date_jalali": "1405/02/31",
        "total_weeks": 16,
        "is_active": True,
    }
    created = client.post("/api/terms", json=payload)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["start_date_jalali"] == "1404/07/01"
    assert body["end_date_jalali"] == "1405/02/31"
    assert body["start_date"] == "2025-09-23"
    assert len(client.get("/api/terms").json()) == 1


def test_teacher_availability_windows(scheduler_client):
    client = scheduler_client
    teacher = client.post(
        "/api/teachers",
        json={"first_name": "علی", "last_name": "رضایی", "code": "T001", "national_code": "4870775529"},
    ).json()
    windows = [{"day_of_week": 4, "start_ordinal": 4, "end_ordinal": 6}]
    response = client.put(
        f"/api/teachers/{teacher['id']}/availability?project_id=1", json=windows
    )
    assert response.status_code == 204, response.text
    got = client.get(f"/api/teachers/{teacher['id']}/availability?project_id=1").json()
    assert got == windows


def test_teacher_hours_enroll_teacher_in_term(scheduler_client):
    client = scheduler_client
    teacher = client.post(
        "/api/teachers", json={"first_name": "مریم", "last_name": "قاسمی", "code": "Q7", "national_code": "1234567890"}
    ).json()
    client.put(
        f"/api/teachers/{teacher['id']}/availability?project_id=7",
        json=[{"day_of_week": 1, "start_ordinal": 0, "end_ordinal": 3}],
    )
    term_teachers = client.get("/api/projects/7/teachers").json()
    assert [row["id"] for row in term_teachers] == [teacher["id"]]
    assert term_teachers[0]["windows"] == 1


def test_parse_endpoint_stores_windows(scheduler_client):
    client = scheduler_client
    teacher = client.post(
        "/api/teachers", json={"first_name": "مریم", "last_name": "قاسمی", "code": "Q1", "national_code": "0140986409"}
    ).json()
    response = client.post(
        f"/api/teachers/{teacher['id']}/availability:parse?project_id=1",
        json={"text": "یکشنبه‌ها ۱۲ تا ۲۰\nدوشنبه‌ها ۱۸ تا ۲۰\nچهارشنبه‌ها ۸ تا ۲۰"},
    )
    assert response.status_code == 200, response.text
    assert len(response.json()) == 3
    stored = client.get(f"/api/teachers/{teacher['id']}/availability?project_id=1").json()
    assert len(stored) == 3


def test_parse_endpoint_rejects_garbage(scheduler_client):
    client = scheduler_client
    teacher = client.post(
        "/api/teachers", json={"first_name": "علی", "last_name": "تست", "code": "Z9", "national_code": "5859832739"}
    ).json()
    response = client.post(
        f"/api/teachers/{teacher['id']}/availability:parse?project_id=1",
        json={"text": "سلام خوبی"},
    )
    assert response.status_code == 422


def test_cohort_bulk_is_idempotent(scheduler_client):
    client = scheduler_client
    faculty = client.post("/api/faculties", json={"name": "علوم انسانی", "code": "HUM"}).json()
    program = client.post(
        "/api/programs",
        json={"name": "مدیریت صنعتی", "code": "IM", "faculty_id": faculty["id"]},
    ).json()
    body = {
        "program_id": program["id"],
        "rows": [
            {"entry_year": 1402, "entry_semester": 1, "population": 20},
            {"entry_year": 1403, "entry_semester": 1, "population": 25},
        ],
    }
    created = client.put("/api/cohorts/bulk", json=body)
    assert created.status_code == 200, created.text
    assert sorted(row["code"] for row in created.json()) == ["4021", "4031"]

    body["rows"][0]["population"] = 22
    client.put("/api/cohorts/bulk", json=body)
    listed = client.get(f"/api/cohorts?program_id={program['id']}").json()
    assert len(listed) == 2
    assert {row["code"]: row["population"] for row in listed}["4021"] == 22


def test_timeslot_replace(scheduler_client):
    client = scheduler_client
    body = [
        {"day_of_week": 0, "ordinal": 0, "start_time": "08:00", "end_time": "10:00", "weight": 4},
        {"day_of_week": 0, "ordinal": 1, "start_time": "10:00", "end_time": "12:00", "weight": 4},
    ]
    assert client.put("/api/timeslots", json=body).status_code == 204
    listed = client.get("/api/timeslots").json()
    assert len(listed) == 2
    assert listed[0]["start_time"] == "08:00"


def test_anonymous_cannot_write(client):
    response = client.post(
        "/api/teachers", json={"first_name": "علی", "last_name": "رضایی", "code": "T1", "national_code": "4697734619"}
    )
    assert response.status_code == 401