import pytest
from fastapi.testclient import TestClient

from app.services.golestan import parse_teachers
from tests.test_golestan_teachers import SAMPLE_XML


def _patch(monkeypatch):
    async def fake_fetch(settings, *, filters=None, faculty="", department=""):
        return parse_teachers(SAMPLE_XML)

    monkeypatch.setattr("app.api.teachers.fetch_teachers", fake_fetch)
    monkeypatch.setenv("GOLESTAN_LOGIN", "u")
    monkeypatch.setenv("GOLESTAN_PASS", "p")


def test_education_admin_can_sync_and_accounts_are_created(education_client, monkeypatch):
    _patch(monkeypatch)
    preview = education_client.post("/api/teachers/golestan/sync", json={})
    assert preview.status_code == 200, preview.text
    assert preview.json()["accounts"] is None

    applied = education_client.post("/api/teachers/golestan/sync", json={"apply": True})
    assert applied.status_code == 200, applied.text
    created = applied.json()["accounts"]["created"]
    assert created >= 1

    # idempotent: second upsert creates nothing new
    again = education_client.post("/api/teachers/golestan/sync", json={"apply": True})
    assert again.json()["accounts"]["created"] == 0


def test_expert_cannot_sync(expert_client, monkeypatch):
    _patch(monkeypatch)
    assert expert_client.post("/api/teachers/golestan/sync", json={"apply": True}).status_code == 403


def test_teacher_logs_in_with_national_code_and_changes_password(
    scheduler_client, client, monkeypatch
):
    _patch(monkeypatch)
    scheduler_client.post("/api/teachers/golestan/sync", json={"apply": True})
    national = next(
        t["national_code"]
        for t in scheduler_client.get("/api/teachers/overview").json()
        if t["national_code"]
    )
    fresh = TestClient(client.app)
    login = fresh.post("/api/auth/login", json={"username": national, "password": national})
    assert login.status_code == 200, login.text
    me = login.json()
    assert me["role"] == "teacher" and me["teacher_id"] and me["must_change_password"] is True

    # teachers must not see the list holding everyone's national code (= default password)
    assert fresh.get("/api/teachers/overview").status_code == 403

    bad = fresh.post(
        "/api/auth/change-password", json={"current_password": "x", "new_password": "newpass1"}
    )
    assert bad.status_code == 400
    ok = fresh.post(
        "/api/auth/change-password",
        json={"current_password": national, "new_password": "newpass1"},
    )
    assert ok.status_code == 200 and ok.json()["must_change_password"] is False

    # re-sync must not reset the changed password
    scheduler_client.post("/api/teachers/golestan/sync", json={"apply": True})
    again = TestClient(client.app)
    assert again.post(
        "/api/auth/login", json={"username": national, "password": national}
    ).status_code == 401
    assert again.post(
        "/api/auth/login", json={"username": national, "password": "newpass1"}
    ).status_code == 200
