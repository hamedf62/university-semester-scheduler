"""API همگام‌سازی گلستان: کار پس‌زمینه، کاتالوگ و مرز نقش‌ها."""

from __future__ import annotations

import pytest

from app.services.golestan import GolestanOffering, golestan_term_code, parse_teachers
from tests.test_golestan_teachers import SAMPLE_XML

OFFERING = GolestanOffering(
    course_group="12345",
    course_name="مبانی مدیریت",
    units_total="3",
    units_practical="1",
    capacity="40",
    enrolled="38",
    faculty_name="دانشکده علوم انسانی",
    dept_name="مدیریت",
    schedule_and_room="درس(نظری): شنبه 08:00-10:00 مکان: کلاس 203 - فنی",
)


def _patch(monkeypatch, *, offerings: list[GolestanOffering] | None = None):
    async def fake_fetch(settings, *, filters=None, faculty="", department=""):
        return parse_teachers(SAMPLE_XML)

    async def fake_offerings(settings, *, term="", faculty="", department=""):
        return offerings if offerings is not None else [OFFERING]

    monkeypatch.setattr("app.api.teachers.fetch_teachers", fake_fetch)
    monkeypatch.setattr("app.api.teachers.fetch_offerings", fake_offerings)
    monkeypatch.setenv("GOLESTAN_LOGIN", "u")
    monkeypatch.setenv("GOLESTAN_PASS", "p")


def test_background_sync_returns_a_pollable_job_id(scheduler_client, monkeypatch):
    _patch(monkeypatch)
    started = scheduler_client.post(
        "/api/teachers/golestan/sync", json={"background": True, "apply": False}
    )
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["job_id"] and body["status"] in {"queued", "running", "done"}

    fetched = scheduler_client.get(f"/api/teachers/golestan/sync/{body['job_id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["job_id"] == body["job_id"]

    latest = scheduler_client.get("/api/teachers/golestan/sync")
    assert latest.status_code == 200
    assert latest.json()["job_id"] == body["job_id"]

    assert scheduler_client.get("/api/teachers/golestan/sync/nope").status_code == 404


def test_catalog_preview_counts_courses_and_rooms(scheduler_client, monkeypatch):
    _patch(monkeypatch)
    preview = scheduler_client.post(
        "/api/teachers/golestan/sync", json={"catalog": True, "term": "1404-1"}
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["plan"]["creates"] == 3
    assert body["catalog_plan"]["courses_creates"] == 1
    assert body["catalog_plan"]["rooms_creates"] >= 1
    assert body["catalog_result"] is None, "پیش‌نمایش نباید کاتالوگ را بنویسد"


async def test_catalog_apply_writes_courses_without_sections(scheduler_client, session, monkeypatch):
    _patch(monkeypatch)
    applied = scheduler_client.post(
        "/api/teachers/golestan/sync",
        json={"catalog": True, "term": "1404-1", "apply": True},
    )
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert body["catalog_result"]["courses_created"] == 1

    courses = scheduler_client.get("/api/courses?size=50").json()
    assert any(course["code"] == "12345" for course in courses["items"])
    # همگام‌سازی کاتالوگ فقط کاتالوگ می‌سازد؛ گروه درس/Section نمی‌سازد.
    from sqlalchemy import func, select

    from app.models import Section

    count = (
        await session.execute(select(func.count()).select_from(Section))
    ).scalar_one()
    assert count == 0


def test_catalog_failure_keeps_the_teacher_sync(scheduler_client, monkeypatch):
    """شکست گزارش ۱۲۴۸ نباید همگام‌سازی اساتید را از بین ببرد."""
    _patch(monkeypatch)

    async def broken_offerings(settings, *, term="", faculty="", department=""):
        from app.services.golestan import GolestanError

        raise GolestanError("۱۲۴۸ در دسترس نیست")

    monkeypatch.setattr("app.api.teachers.fetch_offerings", broken_offerings)
    preview = scheduler_client.post(
        "/api/teachers/golestan/sync", json={"catalog": True, "term": "1404-1"}
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["plan"]["creates"] == 3
    assert body["catalog_plan"] is None
    assert any("۱۲۴۸" in line for line in body["conflicts"])


def test_catalog_term_is_translated_for_golestan(scheduler_client, monkeypatch):
    """کد ترم سامانه به کد گلستان تبدیل می‌شود؛ وگرنه ۱۲۴۸ بی‌صدا خالی است."""
    seen: list[str] = []

    async def recording_offerings(settings, *, term="", faculty="", department=""):
        seen.append(term)
        return [OFFERING]

    _patch(monkeypatch)
    monkeypatch.setattr("app.api.teachers.fetch_offerings", recording_offerings)
    preview = scheduler_client.post(
        "/api/teachers/golestan/sync", json={"catalog": True, "term": "1405-1"}
    )
    assert preview.status_code == 200, preview.text
    assert seen == ["4051"]


def test_catalog_empty_response_is_reported_not_silent(scheduler_client, monkeypatch):
    """ترمِ ناشناخته پاسخ خالی می‌دهد؛ این باید در تعارض‌ها دیده شود."""
    _patch(monkeypatch)

    async def empty_offerings(settings, *, term="", faculty="", department=""):
        return []

    monkeypatch.setattr("app.api.teachers.fetch_offerings", empty_offerings)
    preview = scheduler_client.post(
        "/api/teachers/golestan/sync", json={"catalog": True, "term": "1405-1"}
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["catalog_plan"] is None
    assert any("4051" in line for line in body["conflicts"]), body["conflicts"]


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("1405-1", "4051"),
        ("1404-2", "4042"),
        ("1399-1", "3991"),
        ("4051", "4051"),
        ("14051", "4051"),
        ("1405/1", "4051"),
        ("", ""),
        ("n/a", "n/a"),
    ],
)
def test_golestan_term_code(raw, want):
    assert golestan_term_code(raw) == want


@pytest.mark.parametrize("fixture", ["education_client", "expert_client"])
def test_sync_endpoints_are_scheduler_only(fixture, request, monkeypatch):
    _patch(monkeypatch)
    client = request.getfixturevalue(fixture)
    for method, path in (
        ("post", "/api/teachers/golestan/sync"),
        ("get", "/api/teachers/golestan/sync"),
        ("get", "/api/teachers/golestan/sync/whatever"),
        ("get", "/api/teachers/golestan/status"),
    ):
        if method == "post":
            response = client.post(path, json={})
        else:
            response = client.get(path)
        assert response.status_code == 403, f"{method} {path}: {response.status_code}"
