"""تنها نقطهٔ تبدیل تاریخ در کل برنامه."""

from datetime import date, datetime

import jdatetime

JALALI_FORMAT = "%Y/%m/%d"
_WEEKDAYS_FA = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")


def to_jalali(value) -> str:
    if isinstance(value, datetime):
        value = value.date()
    return jdatetime.date.fromgregorian(date=value).strftime(JALALI_FORMAT)


def from_jalali(value: str) -> date:
    parts = str(value).strip().replace("-", "/").split("/")
    if len(parts) != 3:
        raise ValueError(f"invalid Jalali date: {value!r}")
    year, month, day = (int(p) for p in parts)
    return jdatetime.date(year, month, day).togregorian()


def jalali_weekday_index(value: date) -> int:
    return (value.weekday() + 2) % 7


def jalali_weekday_name(value: date) -> str:
    return _WEEKDAYS_FA[jalali_weekday_index(value)]


def today_jalali() -> str:
    return to_jalali(datetime.now())
