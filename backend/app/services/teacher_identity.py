"""اعتبارسنجی هویت استاد: نام، نام خانوادگی، شمارهٔ استادی و کد ملی.

قواعد این ماژول در همهٔ مسیرهای ورود استاد (API و واردکردن فایل) یکسان است:
نام و نام خانوادگی لازم است و دست‌کم یکی از «شمارهٔ استادی» یا «کد ملی»
باید درج شود. ارقام فارسی/عربی پیش از ذخیره به لاتین تبدیل می‌شوند تا
یکتا بودن شماره‌ها واقعاً برقرار بماند.
"""

from __future__ import annotations

import re

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_CODE_RE = re.compile(r"^[A-Za-z0-9\-_/]{2,20}$")
_NATIONAL_RE = re.compile(r"^\d{10}$")
_SPACES = re.compile(r"\s+")


def normalise(value: str | None, *, digits: bool = True) -> str:
    if value is None:
        return ""
    text = str(value)
    if digits:
        text = text.translate(PERSIAN_DIGITS)
    text = text.replace("\u200c", " ").replace("ي", "ی").replace("ك", "ک")
    return _SPACES.sub(" ", text).strip()


def split_full_name(full_name: str) -> tuple[str, str]:
    """نام کامل وارد‌شده را به (نام، نام خانوادگی) می‌شکند.

    در فهرست‌های گلستان نام خانوادگی مقدم است («آرام مهدیه» = نام خانوادگی
    آرام، نام مهدیه). برای ردیف‌های یک‌کلمه‌ای، همان کلمه نام خانوادگی
    گرفته می‌شود و نام خالی می‌ماند تا کاربر آن را در فرم تکمیل کند.
    """
    cleaned = normalise(full_name, digits=False)
    if not cleaned:
        return "", ""
    parts = cleaned.split(" ")
    if len(parts) == 1:
        return "", parts[0]
    return " ".join(parts[1:]), parts[0]


def validate_identity(
    first_name: str,
    last_name: str,
    code: str | None,
    national_code: str | None,
) -> dict[str, str | None]:
    """نسخهٔ پاک‌شدهٔ هویت استاد یا خطای فارسی (ValueError)."""
    first = normalise(first_name, digits=False)
    last = normalise(last_name, digits=False)
    if not first or not last:
        raise ValueError("نام و نام خانوادگی استاد هر دو الزامی است.")
    if len(first) < 2 or len(last) < 2:
        raise ValueError("نام و نام خانوادگی باید دست‌کم دو حرف باشند.")

    teaching_code = normalise(code).upper() or None
    national = normalise(national_code) or None

    if teaching_code is None or national is None:
        raise ValueError(
            "شمارهٔ استادی گلستان و کد ملی استاد هر دو الزامی‌اند و هر کدام باید انحصاری باشند."
        )
    if teaching_code is not None and not _CODE_RE.match(teaching_code):
        raise ValueError(
            "شمارهٔ استادی فقط می‌تواند شامل حرف، رقم، خط تیره و اسلش باشد (۲ تا ۲۰ نویسه)."
        )
    if national is not None and not _NATIONAL_RE.match(national):
        raise ValueError("کد ملی باید دقیقاً ۱۰ رقم باشد.")

    return {
        "first_name": first,
        "last_name": last,
        "name": f"{first} {last}",
        "code": teaching_code,
        "national_code": national,
    }


def is_temporary_code(code: str | None) -> bool:
    """شماره‌های ساختگی وارد‌کنندهٔ فایل (T0001…) شمارهٔ واقعی گلستان نیستند."""
    return bool(code) and bool(re.fullmatch(r"T\d{4}", code or ""))