"""همگام‌سازی فهرست اساتید از وب‌سرویس گلستان (گزارش ۱۱۳۱).

سه لایه آزموده می‌شود: ساخت درخواست مطابق مستند گلستان، تجزیهٔ پاسخ، و
تطبیق/نوشتن در پایگاه‌داده — به‌همراه یک سرور HTTP محلی که مسیر واقعی
`urllib` تا تجزیه را سرتاسری تمرین می‌کند.
"""

from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import sqlalchemy
from sqlmodel import select

from app.models import Faculty, Teacher
from app.services.golestan import (
    GolestanError,
    GolestanSettings,
    GolestanTeacher,
    apply_plan,
    build_pub_xml,
    fetch_teachers,
    mask_proxy,
    normalise_proxy,
    parse_teachers,
    plan_sync,
)

SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<Root>
  <N tchno="383511" tchname="حمید" tchfamily="رضایی" ssNo="0012345678"
     faculty="دانشکده علوم انسانی" dept="مدیریت" martabeh="استادیار"
     empstat="هیات علمی تمام وقت" email="h.rezaei@sau.ac.ir" />
  <N tchno="390001" tchname="مریم" tchfamily="کاظمی" ssNo="۰۳۲۱۵۴۶۵۸۷"
     dept="حسابداری" />
  <N tchno="391234" tchname="سارا" tchfamily="نوری" ssNo="123" />
</Root>
"""


def _db_teacher(**kwargs) -> Teacher:
    base = {
        "first_name": "مهدیه",
        "last_name": "آرام",
        "name": "آرام مهدیه",
        "code": "T0001",
        "max_sessions_per_week": 20,
        "is_active": True,
    }
    base.update(kwargs)
    return Teacher(**base)


# ── درخواست مطابق مستند ۱۱۲۲ ──────────────────────────────────────────────


def test_pub_matches_the_documented_report_1131_spec():
    assert build_pub_xml() == (
        "<Root>\n"
        '<N id="1" F1="0" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="2" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="4" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="6" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="8" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="10" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="12" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="14" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="16" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="18" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="20" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="22" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="24" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="26" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="27" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="28" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="29" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="30" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        '<N id="32" F1="" T1="" F2="" T2="" A="" S="" Q="" B="" />\n'
        "</Root>"
    )


def test_settings_load_project_env_as_fallback(tmp_path, monkeypatch):
    module = tmp_path / "backend/app/services/golestan.py"
    module.parent.mkdir(parents=True)
    (tmp_path / ".env").write_text("GOLESTAN_LOGIN=root\nGOLESTAN_PASS=root\n")
    (tmp_path / "backend/.env").write_text("GOLESTAN_PASS=backend\n")
    monkeypatch.setattr("app.services.golestan.__file__", str(module))
    for key in ("GOLESTAN_LOGIN", "GOLESTAN_PASS"):
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key)
    settings = GolestanSettings.from_env()
    assert (settings.login, settings.password) == ("root", "backend")


def test_pub_filters_only_the_requested_fields():
    xml = build_pub_xml({4: ("18", "18")})
    assert '<N id="4" F1="18" T1="18"' in xml
    assert '<N id="6" F1="" T1=""' in xml


# ── تجزیهٔ پاسخ ────────────────────────────────────────────────────────────


def test_parse_maps_official_fields_and_persian_digits():
    rows = parse_teachers(SAMPLE_XML)
    assert [row.name for row in rows] == ["حمید رضایی", "مریم کاظمی", "سارا نوری"]

    first = rows[0]
    assert first.code == "383511"
    assert first.national_code == "0012345678"
    assert first.faculty == "دانشکده علوم انسانی"
    assert first.department == "مدیریت"
    assert first.rank == "استادیار"
    assert first.email == "h.rezaei@sau.ac.ir"

    second = rows[1]
    assert second.national_code == "0321546587", "کد ملی با ارقام فارسی باید لاتین شود"
    # کد ملی نامعتبر کنار گذاشته می‌شود ولی رکورد از دست نمی‌رود.
    assert rows[2].national_code is None


def test_parse_accepts_child_element_rows():
    xml = "<Root><p><tchno>400123</tchno><tchname>علی</tchname><tchfamily>محمدی</tchfamily></p></Root>"
    rows = parse_teachers(xml)
    assert len(rows) == 1
    assert rows[0].code == "400123"
    assert rows[0].name == "علی محمدی"


def test_parse_reports_golestan_error_element():
    with pytest.raises(GolestanError, match="دسترسی"):
        parse_teachers("<Root><e>دسترسی به گزارش ندارید</e></Root>")


def test_parse_rejects_dtd_payload():
    with pytest.raises(GolestanError, match="DOCTYPE"):
        parse_teachers('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY y "z">]><Root/>')


# ── برنامهٔ همگام‌سازی ──────────────────────────────────────────────────────


def test_plan_matches_by_code_national_and_reordered_name():
    existing = [
        _db_teacher(code="383511", name="حمید رضایی", first_name="حمید", last_name="رضایی"),
        _db_teacher(
            id=2,
            code=None,
            national_code="3900010001",
            name="کاظمی مریم",
            first_name="مریم",
            last_name="کاظمی",
        ),
        _db_teacher(id=3, code="T0002", name="آرام مهدیه", first_name="", last_name=""),
    ]
    rows = [
        GolestanTeacher(code="383511", first_name="حمید", last_name="رضایی", department="مدیریت"),
        GolestanTeacher(code="", first_name="مریم", last_name="کاظمی", national_code="3900010001"),
        GolestanTeacher(code="390555", first_name="مهدیه", last_name="آرام"),
        GolestanTeacher(code="399999", first_name="تازه", last_name="واردشده"),
    ]
    plan = plan_sync(existing, rows)

    assert [row.name for row in plan.creates] == ["تازه واردشده"]
    changed = {update.incoming.name: update.changes for update in plan.updates}
    assert changed["حمید رضایی"] == {"department": "مدیریت"}
    # رکورد هم‌نام با ترتیب متفاوت کلمات پیدا شد و شمارهٔ ساختگی جای واقعی را داد.
    assert changed["مهدیه آرام"]["code"] == "390555"
    assert changed["مهدیه آرام"]["name"] == "مهدیه آرام"
    assert changed["مهدیه آرام"]["first_name"] == "مهدیه"
    assert len(plan.unchanged) == 1


def test_plan_never_overwrites_a_real_teacher_number():
    existing = [_db_teacher(code="111111", name="حمید رضایی", first_name="حمید", last_name="رضایی")]
    rows = [GolestanTeacher(code="222222", first_name="حمید", last_name="رضایی", national_code="0012345678")]
    plan = plan_sync(existing, rows)
    assert plan.updates == []
    assert plan.creates == []
    assert plan.conflicts and "222222" in plan.conflicts[0]


def test_plan_reports_ambiguous_names_instead_of_guessing():
    existing = [
        _db_teacher(code="1", name="مریم کاظمی", first_name="مریم", last_name="کاظمی"),
        _db_teacher(id=2, code="2", name="مریم کاظمی", first_name="مریم", last_name="کاظمی"),
    ]
    plan = plan_sync(existing, [GolestanTeacher(first_name="مریم", last_name="کاظمی")])
    assert plan.creates == [] and plan.updates == []
    assert "هم‌نام" in plan.conflicts[0]


# ── نوشتن در پایگاه‌داده ────────────────────────────────────────────────────


async def test_apply_creates_teachers_and_faculty_idempotently(session):
    rows = parse_teachers(SAMPLE_XML)
    first = await apply_plan(session, plan_sync([], rows))
    assert (first.created, first.updated) == (3, 0)

    stored = (await session.execute(select(Teacher))).scalars().all()
    rezaei = next(teacher for teacher in stored if teacher.code == "383511")
    assert rezaei.department == "مدیریت"
    faculty = await session.get(Faculty, rezaei.faculty_id)
    assert faculty is not None and faculty.name == "دانشکده علوم انسانی"
    assert faculty.code.startswith("GL-")

    # اجرای دوباره نباید رکورد تکراری بسازد.
    teachers = list((await session.execute(select(Teacher))).scalars().all())
    again = await apply_plan(session, plan_sync(teachers, rows))
    assert again.created == 0
    count = (await session.execute(sqlalchemy.text("SELECT count(*) FROM teacher"))).scalar_one()
    assert count == 3


async def test_apply_skips_rows_without_identifier(session):
    row = GolestanTeacher(first_name="بی", last_name="شناسه")
    result = await apply_plan(session, plan_sync([], [row]))
    assert result.created == 0
    assert result.skipped and "کد ملی" in result.skipped[0]


async def test_apply_replaces_temporary_code(session):
    session.add(_db_teacher(code="T0007", name="آرام مهدیه"))
    await session.commit()
    teachers = list((await session.execute(select(Teacher))).scalars().all())
    rows = [GolestanTeacher(code="390777", first_name="مهدیه", last_name="آرام", department="مدیریت")]
    result = await apply_plan(session, plan_sync(teachers, rows))
    assert result.updated == 1
    stored = (await session.execute(select(Teacher))).scalars().one()
    assert stored.code == "390777"
    assert stored.department == "مدیریت"
    assert stored.max_sessions_per_week == 20, "سیاست آموزشی نباید از گلستان بازنویسی شود"


# ── مسیر واقعی HTTP ─────────────────────────────────────────────────────────


class _Handler(BaseHTTPRequestHandler):
    body = b""
    response = SAMPLE_XML.encode("utf-8")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        _Handler.body = self.rfile.read(length)
        payload = _Handler.response
        self.send_response(200)
        self.send_header("Content-Type", "text/xml; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        return


@pytest.fixture
def golestan_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/GolestanService/gservice.asmx/golInfo"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


async def test_direct_fetch_ignores_ambient_proxy(golestan_server, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "")
    settings = GolestanSettings(url=golestan_server, login="test", password="test")
    assert len(await fetch_teachers(settings)) == 3


async def test_fetch_posts_documented_parameters(golestan_server):
    settings = GolestanSettings(url=golestan_server, login="u", password="p", sec="SEC123")
    rows = await fetch_teachers(settings, filters={6: ("مدیریت", "مدیریت")})
    assert len(rows) == 3

    sent = urllib.parse.parse_qs(_Handler.body.decode("utf-8"))
    assert sent["iFID"] == ["1131"]
    assert sent["sec"] == ["SEC123"]
    assert sent["login"] == ["u"] and sent["pass"] == ["p"]
    assert "UQID=\"17145\"" in sent["pri"][0]
    assert '<N id="6" F1="مدیریت" T1="مدیریت"' in sent["pub"][0]


async def test_fetch_without_credentials_explains_the_problem(monkeypatch):
    for name in ("GOLESTAN_LOGIN", "GOLESTAN_PASS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("app.services.golestan._load_env", lambda: None)
    with pytest.raises(GolestanError, match="تنظیم نشده"):
        await fetch_teachers(GolestanSettings(url="http://127.0.0.1:9/x", login="", password=""))


async def test_fetch_reports_unreachable_host():
    settings = GolestanSettings(url="http://127.0.0.1:9/golInfo", login="u", password="p", timeout=3)
    with pytest.raises(GolestanError, match="اتصال"):
        await fetch_teachers(settings)


# ── نقطهٔ پایانی API ────────────────────────────────────────────────────────


def test_api_preview_then_apply(scheduler_client, session, monkeypatch):
    async def fake_fetch(settings, *, filters=None, faculty="", department=""):
        return parse_teachers(SAMPLE_XML)

    monkeypatch.setattr("app.api.teachers.fetch_teachers", fake_fetch)
    monkeypatch.setenv("GOLESTAN_LOGIN", "u")
    monkeypatch.setenv("GOLESTAN_PASS", "p")

    status = scheduler_client.get("/api/teachers/golestan/status")
    assert status.status_code == 200
    assert status.json()["configured"] is True
    assert status.json()["teachers_in_database"] == 0

    preview = scheduler_client.post("/api/teachers/golestan/sync", json={})
    assert preview.status_code == 200, preview.text
    assert preview.json()["mode"] == "preview"
    assert preview.json()["plan"]["creates"] == 3
    assert preview.json()["result"] is None

    applied = scheduler_client.post("/api/teachers/golestan/sync", json={"apply": True})
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert body["result"]["created"] == 3
    assert body["result"]["updated"] == 0


def test_api_returns_503_when_not_configured(scheduler_client, monkeypatch):
    monkeypatch.delenv("GOLESTAN_LOGIN", raising=False)
    monkeypatch.delenv("GOLESTAN_PASS", raising=False)
    monkeypatch.setattr("app.services.golestan._load_env", lambda: None)
    response = scheduler_client.post("/api/teachers/golestan/sync", json={})
    assert response.status_code == 503
    assert "GOLESTAN_LOGIN" in response.json()["detail"]


def test_json_round_trip_for_offline_import():
    rows = parse_teachers(SAMPLE_XML)
    dumped = json.loads(json.dumps([row.to_dict() for row in rows], ensure_ascii=False))
    restored = [GolestanTeacher.from_dict(item) for item in dumped]
    assert restored[0] == rows[0]
    assert [row.name for row in restored] == [row.name for row in rows]


def test_normalise_proxy_rewrites_socks5_to_remote_dns_and_strips_label():
    # برچسب انتهایی (#socks-18053) برچسب سرویس پروکسی است، نه بخشی از آدرس.
    assert normalise_proxy("socks5://u:p@127.0.0.1:18053#socks-18053") == "socks5h://u:p@127.0.0.1:18053"
    # socks5h یعنی DNS سمت پروکسی؛ برای میزبان‌های فیلترشده لازم است.
    assert normalise_proxy("socks5h://127.0.0.1:1080") == "socks5h://127.0.0.1:1080"
    # بدون scheme → http
    assert normalise_proxy("127.0.0.1:3128") == "http://127.0.0.1:3128"
    assert normalise_proxy("http://proxy.local:3128") == "http://proxy.local:3128"
    assert normalise_proxy("") == ""
    assert normalise_proxy(None) == ""
    assert normalise_proxy("#only-label") == ""


async def test_unreachable_proxy_is_reported_as_proxy_failure():
    settings = GolestanSettings(
        url="http://golestan.invalid/GolestanService/gservice.asmx/golInfo",
        login="someone",
        password="placeholder",
        timeout=3,
        proxy="http://127.0.0.1:9",
    )
    with pytest.raises(GolestanError) as error:
        await fetch_teachers(settings)
    assert "پروکسی" in str(error.value)

def test_mask_proxy_hides_password_but_keeps_host():
    assert mask_proxy("socks5://alice:pw@127.0.0.1:18053") == "socks5://alice:***@127.0.0.1:18053"
    assert mask_proxy("http://127.0.0.1:3128") == "http://127.0.0.1:3128"
    assert mask_proxy(None) is None
