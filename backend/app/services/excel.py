"""خروجی Excel: شیت‌های RTL با سرصفحهٔ فارسی.

شیت «فهرست دروس» ساختار خروجی گلستان است: یک ردیف برای هر گروه درس و ستون
«زمان و مکان ارائه» که همهٔ جلسه‌های آن گروه را در یک سلول می‌آورد.
"""

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.utils.jalali import to_jalali
from app.solver.metrics import normalise_goal_values

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(name="Vazirmatn", bold=True, color="FFFFFF", size=11)
BODY_FONT = Font(name="Vazirmatn", size=10)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

WEEK_SHORT = {"هر دو هفته": "", "هفتهٔ فرد": " (فرد)", "هفتهٔ زوج": " (زوج)"}

#: نام فارسی اهداف برای شیت «اهداف»
GOAL_LABELS = {
    "unassigned": "جلسات بدون زمان",
    "teacher_gap": "وقفهٔ بیکاری استاد",
    "noon": "کلاس در ۱۲–۱۴",
    "student_days": "روزهای حضور دانشجو",
    "slot_preference": "تناسب ساعت با مقطع",
    "student_gap": "وقفهٔ بیکاری دانشجو",
    "teacher_days": "روزهای حضور استاد",
}
STATUS_LABELS = {
    "optimal": "بهینه",
    "feasible": "شدنی",
    "timeout": "زمان تمام شد",
    "skipped": "اجرا نشد",
}


def _write_sheet(workbook, title, headers, rows, widths=None):
    sheet = workbook.create_sheet(title=title)
    sheet.sheet_view.rightToLeft = True
    sheet.freeze_panes = "A2"
    sheet.append(headers)
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    for row in rows:
        sheet.append(row)
    for row in sheet.iter_rows(min_row=2, max_row=max(2, sheet.max_row)):
        for cell in row:
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for index, header in enumerate(headers, start=1):
        width = (widths or {}).get(header) or min(max(len(str(header)) + 4, 12), 40)
        sheet.column_dimensions[get_column_letter(index)].width = width
    if sheet.max_row == 1:
        sheet.append([""] * len(headers))


def _offer_text(item) -> str:
    return (
        f"{item['day_name']} {item['start_time']}-{item['end_time']}"
        f"{WEEK_SHORT.get(item['week_parity'], '')} — {item['room_name'] or 'بدون کلاس'}"
    )


def build_workbook(report, run_meta, generated_at=None) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    stamp = to_jalali(generated_at or datetime.now())

    schedule = report["schedule"]

    # ۱) فهرست دروس — ساختار گلستان
    grouped: dict[tuple, list] = {}
    for item in schedule:
        key = (item["course_code"], item["section_code"], item["teacher_name"])
        grouped.setdefault(key, []).append(item)

    course_rows = []
    for (course_code, section_code, teacher_name), items in sorted(grouped.items()):
        first = items[0]
        course_rows.append(
            [
                f"{course_code}_{section_code}",
                first["course_name"],
                first["units"],
                first["population"],
                teacher_name or "—",
                "\n".join(_offer_text(item) for item in items),
                first["group_names"],
            ]
        )
    _write_sheet(
        workbook,
        "فهرست دروس",
        ["شماره و گروه درس", "نام درس", "واحد", "جمعیت", "استاد",
         "زمان و مکان ارائه", "گروه دانشجویی"],
        course_rows,
        widths={"زمان و مکان ارائه": 46, "نام درس": 32, "گروه دانشجویی": 30},
    )

    # ۲) فهرست کامل جلسات
    _write_sheet(
        workbook,
        "جلسات",
        ["روز", "ساعت شروع", "ساعت پایان", "کد درس", "نام درس", "گروه درسی",
         "شماره جلسه", "استاد", "کلاس", "ظرفیت کلاس", "جمعیت", "هفته", "گروه دانشجویی"],
        [
            [
                item["day_name"], item["start_time"], item["end_time"],
                item["course_code"], item["course_name"], item["section_code"],
                item.get("meeting_index", 0) + 1,
                item["teacher_name"], item["room_name"], item["room_capacity"],
                item["population"], item["week_parity"], item["group_names"],
            ]
            for item in schedule
        ],
        widths={"نام درس": 32, "گروه دانشجویی": 30},
    )

    _write_sheet(
        workbook,
        "برنامه استاد",
        ["استاد", "روز", "ساعت شروع", "ساعت پایان", "نام درس", "گروه درسی", "کلاس", "هفته"],
        [
            [teacher, item["day_name"], item["start_time"], item["end_time"],
             item["course_name"], item["section_code"], item["room_name"],
             item["week_parity"]]
            for teacher, items in sorted(report["by_teacher"].items())
            for item in items
        ],
        widths={"نام درس": 32, "استاد": 24},
    )

    _write_sheet(
        workbook,
        "برنامه گروه",
        ["گروه", "روز", "ساعت شروع", "ساعت پایان", "نام درس", "استاد", "کلاس", "هفته"],
        [
            [group, item["day_name"], item["start_time"], item["end_time"],
             item["course_name"], item["teacher_name"], item["room_name"],
             item["week_parity"]]
            for group, items in sorted(report["by_group"].items())
            for item in items
        ],
        widths={"نام درس": 32, "گروه": 28},
    )

    _write_sheet(
        workbook,
        "برنامه کلاس",
        ["کلاس", "روز", "ساعت شروع", "ساعت پایان", "نام درس", "استاد",
         "گروه", "جمعیت", "هفته"],
        [
            [room, item["day_name"], item["start_time"], item["end_time"],
             item["course_name"], item["teacher_name"], item["group_names"],
             item["population"], item["week_parity"]]
            for room, items in sorted(report["by_room"].items())
            for item in items
        ],
        widths={"نام درس": 32, "گروه": 28},
    )

    _write_sheet(
        workbook,
        "جلسات تخصیص‌نیافته",
        ["شناسه گروه درسی", "شماره جلسه", "نام درس", "علت"],
        [
            [row["section_id"], row["meeting_index"] + 1, row.get("course_name", ""), row["reason"]]
            for row in report["unassigned"]
        ],
        widths={"علت": 50},
    )

    goals = run_meta.get("goals", [])
    goals = normalise_goal_values(list(goals), int((run_meta.get("metrics") or {}).get("weeks") or 1))
    _write_sheet(
        workbook,
        "اهداف",
        ["سطح", "هدف", "مقدار", "وضعیت"],
        [
            [
                i + 1,
                GOAL_LABELS.get(g["name"], g["name"]),
                g["value"] if g["value"] is not None else "—",
                STATUS_LABELS.get(g["status"], g["status"]),
            ]
            for i, g in enumerate(goals)
        ],
    )

    metrics = run_meta.get("metrics", {})
    _write_sheet(
        workbook,
        "سنجه‌ها",
        ["سنجه", "مقدار"],
        [
            ["کل جلسات", metrics.get("total_sessions", 0)],
            ["جلسات زمان‌بندی‌شده", metrics.get("scheduled_sessions", 0)],
            ["جلسات تخصیص‌نیافته", metrics.get("unassigned_sessions", 0)],
            ["بیکاری استاد (ساعت در هفته)", metrics.get("teacher_gap_hours", 0)],
            ["روزهای حضور استاد", metrics.get("teacher_presence_days", 0)],
            ["بیکاری دانشجو (ساعت-نفر)", metrics.get("student_gap_hours", 0)],
            ["روزهای حضور دانشجو", metrics.get("student_presence_days", 0)],
            ["ظرفیت هدررفته (صندلی)", metrics.get("room_waste_seats", 0)],
            ["تاریخ تولید گزارش", stamp],
        ],
    )

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
