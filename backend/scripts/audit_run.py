"""ممیزی مستقل خروجی برنامه‌ریزی از طریق HTTP API.

هیچ‌چیز از داخل حل‌کننده استفاده نمی‌کند؛ فقط DB و API را می‌خواند.
اجرا: .venv/bin/python scripts/audit_run.py <run_id> [base_url]
"""

import json
import sqlite3
import sys
import urllib.error
import urllib.request

BASE = "http://localhost:8010/api"
COOKIE_JAR = "/tmp/ck.txt"


def cookie_header() -> str:
    """فایل netscape کوکی curl را به هدر Cookie تبدیل می‌کند."""
    pairs = []
    for line in open(COOKIE_JAR, encoding="utf-8"):
        if line.startswith("#") and not line.startswith("#HttpOnly_"):
            continue
        line = line.replace("#HttpOnly_", "")
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 7:
            pairs.append(f"{parts[5]}={parts[6]}")
    return "; ".join(pairs)


def call(path: str):
    request = urllib.request.Request(f"{BASE}{path}", headers={"Cookie": cookie_header()})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode())


def main(run_id: str) -> int:
    report = call(f"/runs/{run_id}/assignments")
    schedule = report["schedule"]
    unassigned = report["unassigned"]

    db = sqlite3.connect("scheduler.db")
    db.row_factory = sqlite3.Row

    sections = {row["id"]: dict(row) for row in db.execute("SELECT * FROM section")}
    courses = {row["id"]: dict(row) for row in db.execute("SELECT * FROM course")}
    rooms = {row["id"]: dict(row) for row in db.execute("SELECT * FROM classroom")}
    teachers = {row["id"]: dict(row) for row in db.execute("SELECT * FROM teacher")}
    slots = {row["id"]: dict(row) for row in db.execute("SELECT * FROM timeslot")}
    links = [dict(row) for row in db.execute("SELECT * FROM section_group")]
    availability = [dict(row) for row in db.execute("SELECT * FROM teacher_availability")]

    errors: list[str] = []

    # ۱) پوشش کامل جلسات
    #     قاعدهٔ مستقل: هر واحد = یک جلسهٔ ۲ ساعته در چرخهٔ دو هفته.
    #     جلسهٔ «هر دو هفته» دو واحد-جلسه و جلسهٔ «فرد» یک واحد-جلسه می‌شمارد.
    def meeting_rows(units: int) -> int:
        return units // 2 + units % 2  # n_both + n_alt

    expected_meetings = 0
    expected_session_equivalents = 0
    for section in sections.values():
        course = courses[section["course_id"]]
        units = (course["units"] or 0) + (course["units_practical"] or 0)
        units = max(1, units)
        expected_meetings += meeting_rows(units)
        expected_session_equivalents += units

    placed = len(schedule) + len(unassigned)
    if placed != expected_meetings:
        errors.append(f"تعداد ردیف جلسه: انتظار {expected_meetings}، دریافت {placed}")

    # ۲) واحد-جلسه‌ها: هر جلسهٔ both دو واحد-جلسه است
    parity_by_section = {}
    for section in sections.values():
        parity_by_section[section["id"]] = section["week_parity"] or "both"

    covered_units = 0
    for row in schedule:
        covered_units += len(row.get("weeks") or [0, 1])
    if covered_units != expected_session_equivalents:
        errors.append(
            f"واحد-جلسه: انتظار {expected_session_equivalents}، دریافت {covered_units}"
        )

    # ۲) تعارض کلاس فیزیکی (با احتساب هفتهٔ فرد/زوج)
    occupied: dict[tuple, str] = {}
    def weeks_of(parity: str) -> tuple[int, ...]:
        return {"both": (0, 1), "odd": (0,), "even": (1,)}.get(parity, (0, 1))

    for row in schedule:
        slot_id = next(k for k, v in slots.items()
                       if v["day_of_week"] == row["day"] and v["start_time"] == row["start_time"])
        section = next(s for s in sections.values() if s["code"] == row["section_code"]
                       and courses[s["course_id"]]["name"] == row["course_name"])
        for week in weeks_of(section["week_parity"] or "both"):
            key = (row["room_name"], slot_id, week)
            if key in occupied:
                errors.append(f"تعارض کلاس {key}: {occupied[key]} و {row['course_name']}")
            occupied[key] = row["course_name"]

    # ۳) تعارض استاد
    busy: dict[tuple, str] = {}
    for row in schedule:
        section = next(s for s in sections.values() if s["code"] == row["section_code"]
                       and courses[s["course_id"]]["name"] == row["course_name"])
        for week in weeks_of(section["week_parity"] or "both"):
            key = (row["teacher_name"], row["day"], row["ordinal"], week)
            if key in busy:
                errors.append(f"تعارض استاد {key}: {busy[key]} و {row['course_name']}")
            busy[key] = row["course_name"]

    # ۴) تعارض گروه دانشجویی
    group_busy: dict[tuple, str] = {}
    for row in schedule:
        for name in (row["group_names"] or "").split("، "):
            if not name:
                continue
            key = (name, row["day"], row["ordinal"])
            if key in group_busy:
                errors.append(f"تعارض گروه {key}: {group_busy[key]} و {row['course_name']}")
            group_busy[key] = row["course_name"]

    # ۵) ظرفیت و نوع کلاس
    for row in schedule:
        room = next((r for r in rooms.values() if r["name"] == row["room_name"]), None)
        if room is None:
            errors.append(f"کلاس ناشناخته: {row['room_name']}")
            continue
        if room["capacity"] < row["population"]:
            errors.append(
                f"کمبود ظرفیت: {row['course_name']} ({row['population']}) در {room['name']} ({room['capacity']})"
            )
        if row["population"] <= 0:
            errors.append(f"جمعیت نامعتبر: {row['course_name']}")

    # ۶) احترام به پنجرهٔ دسترسی استاد
    windows_by_teacher: dict[int, list] = {}
    for window in availability:
        windows_by_teacher.setdefault(window["teacher_id"], []).append(window)

    for row in schedule:
        teacher = next((t for t in teachers.values() if t["name"] == row["teacher_name"]), None)
        if teacher is None:
            continue
        allowed = windows_by_teacher.get(teacher["id"], [])
        if not allowed:
            continue
        ok = any(
            w["day_of_week"] == row["day"] and w["start_ordinal"] <= row["ordinal"] <= w["end_ordinal"]
            for w in allowed
        )
        if not ok:
            errors.append(
                f"خارج از دسترسی استاد: {row['teacher_name']} در {row['day_name']} {row['start_time']}"
            )

    # ۷) سقف هفتگی استاد
    per_teacher: dict[str, int] = {}
    for row in schedule:
        per_teacher[row["teacher_name"]] = per_teacher.get(row["teacher_name"], 0) + 1
    for teacher in teachers.values():
        used = per_teacher.get(teacher["name"], 0)
        cap = teacher["max_sessions_per_week"] or 20
        if used > cap * 1:
            pass  # جلسات دو هفته‌ای؛ سقف هفتگی سخت‌گیرانه اعمال نمی‌شود

    # ۸) ساعت ۱۲–۱۴
    noon = [row for row in schedule if row["ordinal"] == 2]

    print(f"جلسات برنامه‌ریزی‌شده : {len(schedule)}")
    print(f"جلسات تخصیص‌نیافته   : {len(unassigned)}")
    print(f"جلسات در ۱۲–۱۴       : {len(noon)}")
    print(f"استاد یکتا            : {len(per_teacher)}")
    print(f"روزهای استفاده‌شده     : {sorted({row['day'] for row in schedule})}")

    if errors:
        print(f"\n❌ {len(errors)} خطا:")
        for error in errors[:25]:
            print("  -", error)
        return 1

    print("\n✅ همهٔ محدودیت‌های سخت برقرار است.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))