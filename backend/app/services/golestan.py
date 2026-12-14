"""وب‌سرویس گلستان: دریافت فهرست کامل اساتید (گزارش ۱۱۳۱) و همگام‌سازی آن.

ساختار `pub`/`pri`/`sec` دقیقاً از مستند «پارامترهای وب‌سرویس گزارشات سیستم
گلستان» (گزارش ۱۱۲۲، بخش گزارش ۱۱۳۱ «اطلاعات استاد») گرفته شده است؛ همان
مستندی که رپوی `hamedf62/golestan` همراه خود دارد.

جریان کار دو مرحله‌ای است و هیچ نوشتنی بدون درخواست صریح انجام نمی‌شود:

    records = await fetch_teachers(settings)      # فقط خواندن
    plan = plan_sync(teachers, records)           # محاسبهٔ تفاوت
    result = await apply_plan(session, plan)      # نوشتن

`plan_sync` خالص است (بدون DB/HTTP) تا هم تست‌پذیر باشد و هم پیش‌نمایش
`--dry-run` بدون هیچ تغییری در پایگاه‌داده ممکن شود.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Faculty, Teacher
from app.services.teacher_identity import is_temporary_code, normalise

#: گزارش ۱۱۳۱ گلستان — «اطلاعات استاد».
REPORT_TEACHERS = 1131
#: گزارش ۱۲۴۸ گلستان — «دروس ارائه شده در ترم».
REPORT_OFFERINGS = 1248

DEFAULT_URL = "http://golestan.sau.ac.ir/GolestanService/gservice.asmx/golInfo"

#: کد امنیتیِ گزارش ۱۱۳۱ در نمونهٔ دانشگاه علم و هنر (مستند ۱۱۲۲).
#: با GOLESTAN_SEC_1131 یا GOLESTAN_SEC قابل بازنویسی است.
DEFAULT_SEC = "7FF42B186C"
DEFAULT_SEC_1248 = "F87E1A81B3"

#: فیلدهای عمومی گزارش ۱۱۳۱ — از مستند، به همان ترتیب `id`.
TEACHER_PUB_IDS = (1, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 27, 28, 29, 30, 32)
OFFERINGS_PUB_IDS = (
    2, 4, 5, 6, 12, 16, 20, 21, 24, 25, 26, 28, 32, 36, 40,
    44, 45, 46, 48, 52, 56, 64, 68, 98, 99, 100, 101, 103, 104, 105, 107, 110,
)

#: فیلتر خاص گزارش ۱۱۳۱ (نوع نامه و نوع پایه) — عیناً از مستند.
TEACHER_PRI_XML = (
    '<Root><N UQID="17145" id="2" F="0" T="" /><N UQID="6" id="6" F="" T="" /></Root>'
)
OFFERINGS_PRI_XML = (
    '<Root>'
    '<N UQID="258" id="1" F="0" T="" />'
    '<N UQID="48" id="4" F="" T="" />'
    '<N UQID="50" id="8" F="" T="" />'
    '<N UQID="52" id="12" F="" T="" />'
    '<N UQID="62" id="16" F="" T="" />'
    '<N UQID="104" id="18" F="1" T="" />'
    '</Root>'
)

#: کلیدهای خروجی گلستان → فیلدهای ما. چند نام برای هر فیلد چون نسخه‌های
#: مختلف گلستان کلیدها را با حروف بزرگ/کوچک متفاوت برمی‌گردانند.
_ALIASES: dict[str, tuple[str, ...]] = {
    "code": ("tchno", "tchcode", "teacode", "teacherno"),
    "first_name": ("tchname", "firstname", "first_name"),
    "last_name": ("tchfamily", "lastname", "last_name", "family"),
    "national_code": ("ssno", "nationalcode", "national_code", "melli"),
    "faculty": ("faculty", "facname", "fac", "faculty_name", "facultyname"),
    "department": ("dept", "deptname", "grp", "group", "department", "dept_name"),
    "rank": ("martabeh", "rank", "martabe"),
    "employment": ("empstat", "employment", "employeestatus"),
    "email": ("email", "mail", "tchemail", "emailaddr"),
    "mobile": ("mobile", "cellphone", "mobile_no"),
}

_NATIONAL_RE = re.compile(r"^\d{10}$")
_TAG_RE = re.compile(r"^\{.*\}")


class GolestanError(RuntimeError):
    """خطای ارتباط یا پاسخ وب‌سرویس گلستان (پیام فارسی و قابل نمایش)."""


# ── تنظیمات ─────────────────────────────────────────────────────────────────


def _load_env() -> None:
    """متغیرهای `backend/.env` را (اگر python-dotenv نصب باشد) می‌خواند."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv اختیاری است
        return
    backend = Path(__file__).resolve().parents[2]
    for path in (backend / ".env", backend.parent / ".env"):
        if path.is_file():
            load_dotenv(dotenv_path=path, override=False)


@dataclass(frozen=True)
class GolestanSettings:
    """اطلاعات اتصال به وب‌سرویس گلستان (رمز در repr چاپ نمی‌شود)."""

    url: str = DEFAULT_URL
    login: str = ""
    password: str = field(default="", repr=False)
    sec: str = DEFAULT_SEC
    sec_1248: str = DEFAULT_SEC_1248
    timeout: int = 180
    proxy: str | None = None
    cookies: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.login and self.password)

    @classmethod
    def from_env(cls, **overrides) -> GolestanSettings:
        _load_env()
        values = {
            "url": os.getenv("GOLESTAN_URL", DEFAULT_URL),
            "login": os.getenv("GOLESTAN_LOGIN", ""),
            "password": os.getenv("GOLESTAN_PASS", ""),
            "sec": os.getenv("GOLESTAN_SEC_1131") or os.getenv("GOLESTAN_SEC") or DEFAULT_SEC,
            "sec_1248": os.getenv("GOLESTAN_SEC_1248") or DEFAULT_SEC_1248,
            "timeout": int(os.getenv("GOLESTAN_TIMEOUT", "180") or 180),
            "proxy": os.getenv("GOLESTAN_PROXY") or None,
            "cookies": os.getenv("GOLESTAN_COOKIES", ""),
        }
        values.update({key: value for key, value in overrides.items() if value is not None})
        return cls(**values)


# ── ساخت درخواست ────────────────────────────────────────────────────────────


def build_pub_xml(filters: dict[int, tuple[str, str]] | None = None) -> str:
    """فیلتر عمومی گزارش ۱۱۳۱.

    `filters` = {id: (از، تا)}؛ مثلاً {4: ("18", "18")} یعنی فقط دانشکدهٔ
    شمارهٔ ۱۸ و {6: ("مدیریت", "مدیریت")} یعنی فقط گروه آموزشی مدیریت.
    """
    parts = ["<Root>"]
    for field_id in TEACHER_PUB_IDS:
        start = end = ""
        if field_id == 1:
            start = "0"  # واحد/مرکز: مستند همیشه F1="0"
        if filters and field_id in filters:
            start, end = filters[field_id]
        parts.append(
            f'<N id="{field_id}" F1="{start}" T1="{end}"'
            ' F2="" T2="" A="" S="" Q="" B="" />'
        )
    parts.append("</Root>")
    return "\n".join(parts)


def build_pri_xml() -> str:
    return TEACHER_PRI_XML


def _body(
    settings: GolestanSettings,
    pub_xml: str,
    pri_xml: str,
    mor_xml: str = "",
    *,
    report_id: int = REPORT_TEACHERS,
    sec_override: str | None = None,
) -> bytes:
    return urllib.parse.urlencode(
        {
            "login": settings.login,
            "pass": settings.password,
            "sec": sec_override or settings.sec,
            "pub": pub_xml,
            "pri": pri_xml,
            "mor": mor_xml,
            "iFID": str(report_id),
        }
    ).encode("utf-8")


def mask_proxy(proxy: str | None) -> str | None:
    """رمز پروکسی را برای نمایش در API/لاگ پاک می‌کند."""
    if not proxy or "@" not in proxy:
        return proxy
    scheme, _, rest = proxy.partition("://")
    userinfo, _, host = rest.rpartition("@")
    user, _, _secret = userinfo.partition(":")
    masked = f"{user}:***" if _secret else user
    return f"{scheme}://{masked}@{host}"


def normalise_proxy(proxy: str | None) -> str:
    """آدرس پروکسی را برای httpx آماده می‌کند.

    * برچسب انتهایی (`...#socks-18053`) حذف می‌شود.
    * `socks5://` به `socks5h://` تبدیل می‌شود تا DNS سمت پروکسی حل شود؛
      وگرنه نام میزبان دانشگاه باید از همین سرور قابل resolve باشد.
    * بدون scheme، `http://` در نظر گرفته می‌شود.
    """
    if not proxy:
        return ""
    value = proxy.split("#", 1)[0].strip()
    if not value:
        return ""
    if "://" not in value:
        value = "http://" + value
    scheme, rest = value.split("://", 1)
    scheme = scheme.lower()
    if scheme in {"socks5", "socks"}:
        scheme = "socks5h"
    elif scheme in {"socks4"}:
        scheme = "socks4a"
    return f"{scheme}://{rest}"


def _post(settings: GolestanSettings, body: bytes) -> str:
    import httpx

    proxy = normalise_proxy(settings.proxy)
    headers = {
        "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
        "User-Agent": "university-semester-scheduler/1.0",
    }
    if settings.cookies:
        headers["Cookie"] = settings.cookies
    try:
        with httpx.Client(
            proxy=proxy or None, trust_env=False, timeout=settings.timeout, follow_redirects=True
        ) as client:
            response = client.post(settings.url, content=body, headers=headers)
    except httpx.ProxyError as exc:
        raise GolestanError(
            f"پروکسی {proxy} پاسخ نداد ({exc}). درستی آدرس/کاربری/رمز پروکسی و "
            "روشن بودن سرویس پروکسی را بررسی کنید."
        ) from exc
    except httpx.HTTPError as exc:
        detail = f" (پروکسی: {mask_proxy(proxy)})" if proxy else ""
        raise GolestanError(
            f"اتصال به {settings.url} برقرار نشد ({type(exc).__name__}: {exc}){detail}. "
            "دسترسی شبکه به سرور گلستان یا تنظیمات اتصال را بررسی کنید."
        ) from exc
    except ImportError as exc:  # socksio نصب نیست
        raise GolestanError(
            "برای پروکسی socks به بستهٔ socksio نیاز است: uv pip install 'httpx[socks]'"
        ) from exc
    if response.status_code >= 400:
        raise GolestanError(
            f"وب‌سرویس گلستان کد HTTP {response.status_code} برگرداند. "
            "نام کاربری/رمز/کد امنیتی یا دسترسی گزارش را بررسی کنید."
        )
    return response.content.decode("utf-8", errors="replace")


def _row_values(element: ET.Element) -> dict[str, str]:
    """مقادیر یک ردیف خروجی — هم به‌صورت attribute و هم فرزند-element."""
    values: dict[str, str] = {}
    for key, value in element.attrib.items():
        values[_TAG_RE.sub("", key).strip().lower()] = (value or "").strip()
    for child in element:
        text = (child.text or "").strip()
        if text:
            values.setdefault(_TAG_RE.sub("", child.tag).strip().lower(), text)
    return values


def parse_teachers(xml_text: str, *, faculty: str = "", department: str = "") -> list[GolestanTeacher]:
    """پاسخ XML گزارش ۱۱۳۱ را به رکوردهای استاد تبدیل می‌کند.

    `faculty`/`department` مقادیر پیش‌فرضی هستند که وقتی خروجی خودش نام
    دانشکده/گروه را برنگرداند (فیلترشده) استفاده می‌شوند.

    امنیت: پاسخ از یک سرویس بیرونی می‌آید؛ defusedxml نصب نیست، پس پیش از
    تجزیه هر DOCTYPE/ENTITY رد می‌شود (دفاع در برابر XXE و billion-laughs)
    و اندازهٔ پاسخ سقف دارد.
    """
    if len(xml_text) > 64 * 1024 * 1024:
        raise GolestanError("پاسخ وب‌سرویس بیش از ۶۴ مگابایت است؛ به‌عنوان پاسخ معتبر پذیرفته نشد.")
    if "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        raise GolestanError("پاسخ وب‌سرویس شامل تعریف DOCTYPE/ENTITY بود و برای امنیت رد شد.")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise GolestanError("پاسخ وب‌سرویس گلستان XML معتبر نبود.") from exc

    for element in root.iter():
        if _TAG_RE.sub("", element.tag).lower() == "e" and (element.text or "").strip():
            raise GolestanError((element.text or "").strip())

    teachers: list[GolestanTeacher] = []
    # گلستان استادی را که در چند دانشکده/گروه عضو است چند بار برمی‌گرداند؛
    # ردیف تکراری (همان شمارهٔ استادی و همان نام) نباید «تعارض تکراری» بسازد.
    seen: set[tuple[str, str, str]] = set()
    for element in root.iter():
        tag = _TAG_RE.sub("", element.tag).lower()
        if tag not in {"n", "p", "row", "r"}:
            continue
        values = _row_values(element)
        if not any(alias in values for aliases in _ALIASES.values() for alias in aliases):
            continue
        teacher = _to_teacher(values, faculty=faculty, department=department)
        if teacher is None:
            continue
        signature = (teacher.code, teacher.first_name, teacher.last_name)
        if teacher.code and signature in seen:
            continue
        seen.add(signature)
        teachers.append(teacher)
    return teachers


def _pick(values: dict[str, str], field_name: str) -> str:
    for alias in _ALIASES[field_name]:
        value = values.get(alias, "")
        if value:
            return value
    return ""


def _to_teacher(
    values: dict[str, str], *, faculty: str = "", department: str = ""
) -> GolestanTeacher | None:
    first = normalise(_pick(values, "first_name"), digits=False)
    last = normalise(_pick(values, "last_name"), digits=False)
    code = normalise(_pick(values, "code"))
    if not first and not last:
        return None
    national = normalise(_pick(values, "national_code"))
    return GolestanTeacher(
        code=code,
        first_name=first,
        last_name=last,
        national_code=national if _NATIONAL_RE.match(national) else None,
        faculty=normalise(_pick(values, "faculty"), digits=False) or faculty,
        department=normalise(_pick(values, "department"), digits=False) or department,
        rank=normalise(_pick(values, "rank"), digits=False),
        employment=normalise(_pick(values, "employment"), digits=False),
        email=normalise(_pick(values, "email"), digits=False),
        mobile=normalise(_pick(values, "mobile")),
        raw=values,
    )


@dataclass(frozen=True)
class GolestanTeacher:
    """یک ردیف گزارش ۱۱۳۱ در شکل به‌کار ما."""

    code: str = ""
    first_name: str = ""
    last_name: str = ""
    national_code: str | None = None
    faculty: str = ""
    department: str = ""
    rank: str = ""
    employment: str = ""
    email: str = ""
    mobile: str = ""
    raw: dict[str, str] = field(default_factory=dict, compare=False)

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def name_key(self) -> str:
        return " ".join(sorted({*self.first_name.split(), *self.last_name.split()}))

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "national_code": self.national_code,
            "faculty": self.faculty,
            "department": self.department,
            "rank": self.rank,
            "employment": self.employment,
            "email": self.email,
            "mobile": self.mobile,
        }

    @classmethod
    def from_dict(cls, data: dict) -> GolestanTeacher:
        allowed = {
            "code",
            "first_name",
            "last_name",
            "national_code",
            "faculty",
            "department",
            "rank",
            "employment",
            "email",
            "mobile",
        }
        return cls(**{key: value for key, value in data.items() if key in allowed})


async def fetch_teachers(
    settings: GolestanSettings | None = None,
    *,
    filters: dict[int, tuple[str, str]] | None = None,
    faculty: str = "",
    department: str = "",
) -> list[GolestanTeacher]:
    """فهرست اساتید را از وب‌سرویس می‌خواند (بدون هیچ نوشتنی)."""
    settings = settings or GolestanSettings.from_env()
    if not settings.configured:
        raise GolestanError(
            "نام کاربری و رمز وب‌سرویس گلستان تنظیم نشده است "
            "(GOLESTAN_LOGIN و GOLESTAN_PASS در backend/.env یا محیط)."
        )
    if filters and 4 in filters and not faculty:
        faculty = filters[4][0]
    if filters and 6 in filters and not department:
        department = filters[6][0]

    body = _body(settings, build_pub_xml(filters), build_pri_xml())
    xml_text = await asyncio.to_thread(_post, settings, body)
    return parse_teachers(xml_text, faculty=faculty, department=department)


async def fetch_teachers_xml(
    settings: GolestanSettings | None = None,
    *,
    filters: dict[int, tuple[str, str]] | None = None,
) -> str:
    """متن خام XML — برای بایگانی/عیب‌یابی نگه داشته می‌شود."""
    settings = settings or GolestanSettings.from_env()
    if not settings.configured:
        raise GolestanError("نام کاربری و رمز وب‌سرویس گلستان تنظیم نشده است.")
    body = _body(settings, build_pub_xml(filters), build_pri_xml())
    return await asyncio.to_thread(_post, settings, body)


@dataclass(frozen=True)
class GolestanOffering:
    """رکورد خام یک درس ارائه‌شده در ترم از گزارش ۱۲۴۸ گلستان."""

    teacher_code: str = ""
    teacher_name: str = ""
    center_code: str = ""
    center_name: str = ""
    faculty_code: str = ""
    faculty_name: str = ""
    dept_code: str = ""
    dept_name: str = ""
    course_group: str = ""
    course_name: str = ""
    units_total: str = ""
    units_practical: str = ""
    capacity: str = ""
    enrolled: str = ""
    gender: str = ""
    teacher: str = ""
    schedule_and_room: str = ""
    exam_date: str = ""
    exam_time: str = ""
    notes: str = ""
    degree_code: str = ""
    degree_name: str = ""


def build_offerings_pub_xml(
    *, term: str = "", faculty: str = "", department: str = ""
) -> str:
    """ساخت XML فیلتر عمومی گزارش ۱۲۴۸ مطابق مستند."""
    parts = ["<Root>"]
    for field_id in OFFERINGS_PUB_IDS:
        start = ""
        if field_id == 2 and term:
            start = term
        elif field_id == 5:
            start = "0"
        elif field_id == 6:
            start = "1"
        elif field_id == 12 and faculty:
            start = faculty
        elif field_id == 16 and department:
            start = department
        parts.append(
            f'<N id="{field_id}" F1="{start}" T1="" F2="" T2="" A="" S="" Q="" B="" />'
        )
    parts.append("</Root>")
    return "\n".join(parts)


def parse_offerings(xml_text: str) -> list[GolestanOffering]:
    """تبدیل خروجی XML گزارش ۱۲۴۸ (ستون‌های C1 تا C29) به رکوردهای ارائه."""
    xml_text = xml_text.strip()
    if not xml_text:
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise GolestanError(f"پاسخ XML نامعتبر از گلستان (گزارش ۱۲۴۸): {exc}") from exc

    rows: list[GolestanOffering] = []
    for element in root.iter():
        vals = _row_values(element)
        if not vals or not (vals.get("c9") or vals.get("c10")):
            continue
        rows.append(
            GolestanOffering(
                teacher_code=vals.get("c1", ""),
                teacher_name=vals.get("c2", ""),
                center_code=vals.get("c3", ""),
                center_name=vals.get("c4", ""),
                faculty_code=vals.get("c5", ""),
                faculty_name=vals.get("c6", ""),
                dept_code=vals.get("c7", ""),
                dept_name=vals.get("c8", ""),
                course_group=vals.get("c9", ""),
                course_name=vals.get("c10", ""),
                units_total=vals.get("c11", ""),
                units_practical=vals.get("c12", ""),
                capacity=vals.get("c13", ""),
                enrolled=vals.get("c14", ""),
                gender=vals.get("c15", ""),
                teacher=vals.get("c16", ""),
                schedule_and_room=vals.get("c17", ""),
                exam_date=vals.get("c18", ""),
                exam_time=vals.get("c19", ""),
                notes=vals.get("c20", ""),
                degree_code=vals.get("c21", ""),
                degree_name=vals.get("c22", ""),
            )
        )
    return rows


async def fetch_offerings(
    settings: GolestanSettings | None = None,
    *,
    term: str = "",
    faculty: str = "",
    department: str = "",
) -> list[GolestanOffering]:
    """فهرست دروس ارائه‌شده و زمان/کلاس را از گزارش ۱۲۴۸ گلستان می‌خواند."""
    settings = settings or GolestanSettings.from_env()
    if not settings.configured:
        raise GolestanError("نام کاربری و رمز وب‌سرویس گلستان تنظیم نشده است.")
    sec_1248 = os.getenv("GOLESTAN_SEC_1248") or DEFAULT_SEC_1248
    pub_xml = build_offerings_pub_xml(term=term, faculty=faculty, department=department)
    body = _body(
        settings,
        pub_xml,
        OFFERINGS_PRI_XML,
        report_id=REPORT_OFFERINGS,
        sec_override=sec_1248,
    )
    xml_text = await asyncio.to_thread(_post, settings, body)
    return parse_offerings(xml_text)


# ── برنامهٔ همگام‌سازی (خالص، بدون DB) ──────────────────────────────────────


@dataclass
class PlannedUpdate:
    teacher: Teacher
    changes: dict[str, object]
    incoming: GolestanTeacher


@dataclass
class SyncPlan:
    creates: list[GolestanTeacher] = field(default_factory=list)
    updates: list[PlannedUpdate] = field(default_factory=list)
    unchanged: list[GolestanTeacher] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.creates or self.updates)

    def summary(self) -> dict:
        return {
            "sources": len(self.creates) + len(self.updates) + len(self.unchanged),
            "creates": len(self.creates),
            "updates": len(self.updates),
            "unchanged": len(self.unchanged),
            "conflicts": len(self.conflicts),
        }


def _teacher_name_key(teacher: Teacher) -> str:
    first = teacher.first_name or teacher.name
    last = teacher.last_name if teacher.first_name else ""
    return " ".join(sorted({*first.split(), *last.split()}))


def plan_sync(teachers: list[Teacher], rows: list[GolestanTeacher]) -> SyncPlan:
    """تفاوت فهرست فعلی و رکوردهای گلستان را حساب می‌کند.

    ترتیب تطبیق: شمارهٔ استادی → کد ملی → نام کامل (بی‌توجه به ترتیب کلمات).
    هیچ رکوردی حذف نمی‌شود؛ رکوردهای گلستان که در پایگاه‌داده نیستند ساخته
    می‌شوند و اساتید فعلی که در گلستان نیستند دست‌نخورده می‌مانند.
    """
    plan = SyncPlan()
    by_code = {teacher.code: teacher for teacher in teachers if teacher.code}
    by_national = {
        teacher.national_code: teacher for teacher in teachers if teacher.national_code
    }
    by_name: dict[str, list[Teacher]] = {}
    for teacher in teachers:
        by_name.setdefault(_teacher_name_key(teacher), []).append(teacher)

    seen_codes: dict[str, GolestanTeacher] = {}
    seen_national: dict[str, GolestanTeacher] = {}

    for row in rows:
        if not row.name:
            continue
        if row.code:
            twin = seen_codes.get(row.code)
            if twin is not None and twin.name != row.name:
                plan.conflicts.append(
                    f"شمارهٔ استادی «{row.code}» در پاسخ گلستان برای دو نفر آمد "
                    f"(«{twin.name}» و «{row.name}»)."
                )
                continue
            seen_codes[row.code] = row
        if row.national_code:
            twin = seen_national.get(row.national_code)
            if twin is not None and twin.name != row.name:
                plan.conflicts.append(
                    f"کد ملی «{row.national_code}» در پاسخ گلستان برای دو نفر آمد "
                    f"(«{twin.name}» و «{row.name}»)."
                )
                continue
            seen_national[row.national_code] = row

        target = None
        if row.code:
            target = by_code.get(row.code)
        if target is None and row.national_code:
            target = by_national.get(row.national_code)
        if target is None:
            matches = by_name.get(row.name_key, [])
            if len(matches) > 1:
                plan.conflicts.append(
                    f"«{row.name}» در پایگاه‌داده {len(matches)} رکورد هم‌نام دارد و "
                    "شمارهٔ استادی/کد ملی نداشت؛ برای تطبیق دستی نگه داشته شد."
                )
                continue
            target = matches[0] if matches else None

        if target is not None:
            # شمارهٔ ساختگی (T0001…) شمارهٔ واقعی نیست و مانع تطبیق نمی‌شود؛
            # ولی دو شمارهٔ واقعیِ متفاوت باید به تصمیم انسان برسد.
            real_code = target.code if target.code and not is_temporary_code(target.code) else None
            if row.code and real_code and real_code != row.code:
                plan.conflicts.append(
                    f"«{row.name}»: کد ملی/نام به استادی با شمارهٔ «{real_code}» می‌خورد "
                    f"ولی گلستان شمارهٔ «{row.code}» می‌دهد؛ خودکار تغییر نداد."
                )
                continue
            if (
                row.national_code
                and target.national_code
                and target.national_code != row.national_code
            ):
                plan.conflicts.append(
                    f"«{row.name}»: کد ملی پایگاه‌داده «{target.national_code}» با گلستان "
                    f"«{row.national_code}» یکی نیست؛ خودکار تغییر نداد."
                )
                continue

        if target is None:
            plan.creates.append(row)
            continue

        changes = _changes_for(target, row)
        if changes:
            plan.updates.append(PlannedUpdate(teacher=target, changes=changes, incoming=row))
        else:
            plan.unchanged.append(row)

    return plan


def _changes_for(teacher: Teacher, row: GolestanTeacher) -> dict[str, object]:
    changes: dict[str, object] = {}

    # شمارهٔ ساختگی T0001 یا خالی جای خودش را به شمارهٔ واقعی می‌دهد؛
    # ولی یک شمارهٔ واقعیِ متفاوت را بی‌صدا عوض نمی‌کنیم.
    if (
        row.code
        and teacher.code != row.code
        and (not teacher.code or is_temporary_code(teacher.code))
    ):
        changes["code"] = row.code
    if row.national_code and not teacher.national_code:
        changes["national_code"] = row.national_code
    # مقایسه بر پایهٔ مجموعهٔ واژه‌های نام است، نه ترتیب آن: «آرام مهدیه» و
    # «مهدیه آرام» یک نفرند و نوسان ترتیب نباید هر همگام‌سازی «تغییر» بسازد.
    feed_key = " ".join(sorted({*row.first_name.split(), *row.last_name.split()}))
    if row.name and feed_key and feed_key != _teacher_name_key(teacher):
        changes["name"] = row.name
        if row.first_name:
            changes["first_name"] = row.first_name
        if row.last_name:
            changes["last_name"] = row.last_name
    elif row.name:
        # همان شخص: فقط اجزای خالی تکمیل و نام به ترتیب متعارف بازسازی می‌شود.
        if row.first_name and not teacher.first_name:
            changes["first_name"] = row.first_name
        if row.last_name and not teacher.last_name:
            changes["last_name"] = row.last_name
        if "first_name" in changes or "last_name" in changes:
            first = changes.get("first_name", teacher.first_name)
            last = changes.get("last_name", teacher.last_name)
            changes["name"] = f"{first} {last}".strip()
    if row.department and getattr(teacher, "department", "") != row.department:
        changes["department"] = row.department
    return changes


# ── اعمال برنامه ────────────────────────────────────────────────────────────


def _faculty_code(name: str) -> str:
    return "GL-" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:8].upper()


async def _resolve_faculty(
    session: AsyncSession, name: str, cache: dict[str, Faculty]
) -> Faculty | None:
    """دانشکده را با نام پیدا می‌کند و اگر نبود می‌سازد (کد پایدار از نام)."""
    cleaned = normalise(name, digits=False)
    if not cleaned:
        return None
    if cleaned in cache:
        return cache[cleaned]
    faculty = (
        await session.execute(select(Faculty).where(Faculty.name == cleaned))
    ).scalars().first()
    if faculty is None:
        code = _faculty_code(cleaned)
        faculty = (
            await session.execute(select(Faculty).where(Faculty.code == code))
        ).scalars().first()
        if faculty is None:
            faculty = Faculty(name=cleaned, code=code)
            session.add(faculty)
            await session.flush()
    cache[cleaned] = faculty
    return faculty


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    created_names: list[str] = field(default_factory=list)
    updated_names: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "created": self.created,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "skipped": len(self.skipped),
            "conflicts": len(self.conflicts),
            "created_names": self.created_names[:20],
            "updated_names": self.updated_names[:20],
        }


async def apply_plan(
    session: AsyncSession, plan: SyncPlan, *, extra_conflicts: list[str] | None = None
) -> SyncResult:
    """برنامه را در پایگاه‌داده می‌نویسد (commit در پایان).

    `max_sessions_per_week` و `is_active` عمداً دست نمی‌خورند: این‌ها سیاست
    آموزشی‌اند نه دادهٔ گلستان.
    """
    result = SyncResult(
        unchanged=len(plan.unchanged), conflicts=list(plan.conflicts) + list(extra_conflicts or [])
    )
    cache: dict[str, Faculty] = {}

    for row in plan.creates:
        if not row.code and not row.national_code:
            result.skipped.append(
                f"«{row.name}»: نه شمارهٔ استادی داشت نه کد ملی؛ طبق قاعدهٔ هویت ثبت نشد."
            )
            continue
        exists = None
        if row.code:
            exists = (
                await session.execute(select(Teacher).where(Teacher.code == row.code))
            ).scalars().first()
        if exists is None and row.national_code:
            exists = (
                await session.execute(
                    select(Teacher).where(Teacher.national_code == row.national_code)
                )
            ).scalars().first()
        if exists is not None:
            result.conflicts.append(f"«{row.name}» با «{exists.name}» تکراری است؛ ساخته نشد.")
            continue
        faculty = await _resolve_faculty(session, row.faculty, cache)
        session.add(
            Teacher(
                first_name=row.first_name,
                last_name=row.last_name,
                name=row.name,
                code=row.code or None,
                national_code=row.national_code,
                faculty_id=faculty.id if faculty else None,
                department=row.department,
                is_active=True,
            )
        )
        result.created += 1
        result.created_names.append(row.name)

    for update in plan.updates:
        if update.incoming.faculty:
            faculty = await _resolve_faculty(session, update.incoming.faculty, cache)
            if faculty is not None and update.teacher.faculty_id != faculty.id:
                update.changes["faculty_id"] = faculty.id
        for field_name, value in update.changes.items():
            setattr(update.teacher, field_name, value)
        session.add(update.teacher)
        result.updated += 1
        result.updated_names.append(update.teacher.name)

    await session.commit()
    return result