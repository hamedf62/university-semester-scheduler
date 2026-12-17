"""ورود فایل ارائهٔ دروس: تطبیق کلاس فیزیکی و استاد.

هر دو آزمون یک باگ واقعی را قفل می‌کنند که پیش از این باعث می‌شد دادهٔ فایل
بی‌صدا خراب وارد شود: کلاس‌ها همه کد «R-…» می‌گرفتند و هیچ گروه درسی استاد
نمی‌گرفت.
"""

from sqlalchemy import delete
from sqlmodel import select

from app.services.import_offerings import (
    ParsedSection,
    ParsedSession,
    ParsedWorkbook,
    name_key,
    parse_workbook,
    room_of,
)


def test_classroom_number_is_parsed_from_arabic_spelling():
    """متن مکان با «ك» و «ي» عربی می‌آید و `normalise` آن را فارسی می‌کند."""
    code, _name, kind = room_of(
        "دانشكده علوم انساني يزد كلاس شماره 311-انساني", "علوم انساني يزد"
    )
    assert code == "H-311"
    assert kind == "normal"


def test_engineering_classroom_uses_its_own_prefix():
    code, _name, _kind = room_of("دانشكده فني و مهندسي كلاس شماره 214 فني", "علوم انساني يزد")
    assert code == "E-214"


def test_classroom_without_the_word_shomare():
    code, _name, _kind = room_of("دانشكده علوم انساني يزد كلاس 323-انساني", "علوم انساني يزد")
    assert code == "H-323"


def test_name_key_ignores_word_order():
    """گلستان نام خانوادگی را مقدم می‌آورد، سامانه برعکس ذخیره می‌کند."""
    assert name_key("آرام مهدیه") == name_key("مهدیه آرام")
    assert name_key("آيت الله آرزو السادات") == name_key("الله آرزو السادات آیت")


async def test_import_links_sections_to_matching_teachers(session):
    """گروه‌های درس باید استاد بگیرند، نه اینکه بی‌استاد بمانند."""
    from app.models import Section, Teacher, TeacherCourse
    from app.services.import_offerings import import_workbook

    meeting = ParsedSession(
        "ت", 0, "08:00", "10:00", "both", "کلاس ۱۲۳", "H-123", "کلاس ۱۲۳", "normal"
    )
    workbook = ParsedWorkbook(
        "علوم انسانی یزد",
        "18",
        [
            # نام به ترتیب گلستان: نام خانوادگی اول.
            ParsedSection("101", "01", "درس", 2, 0, 30, 25, "", "آرام مهدیه", "مدیریت", [meeting]),
        ],
    )
    await import_workbook(session, workbook)

    section = await session.scalar(select(Section))
    teacher = await session.scalar(select(Teacher))
    assert teacher is not None
    assert section.teacher_id == teacher.id
    assert (teacher.first_name, teacher.last_name) == ("مهدیه", "آرام")
    assert await session.scalar(select(TeacherCourse.teacher_id)) == teacher.id


async def test_import_leaves_ambiguous_names_unassigned(session):
    """دو استاد هم‌نام را نمی‌شود حدس زد؛ گروه درس بی‌استاد می‌ماند و هشدار می‌آید."""
    from app.models import Section, Teacher
    from app.services.import_offerings import import_workbook

    for code, first in (("1001", "محمد"), ("1002", "محمد")):
        session.add(
            Teacher(first_name=first, last_name="زارع", name=f"{first} زارع", code=code)
        )
    await session.commit()

    meeting = ParsedSession(
        "ت", 0, "08:00", "10:00", "both", "کلاس ۱۲۳", "H-123", "کلاس ۱۲۳", "normal"
    )
    workbook = ParsedWorkbook(
        "علوم انسانی یزد",
        "18",
        [ParsedSection("101", "01", "درس", 2, 0, 30, 25, "", "زارع محمد", "مدیریت", [meeting])],
    )
    result = await import_workbook(session, workbook)

    section = await session.scalar(select(Section))
    assert section.teacher_id is None
    assert any("هم‌نام" in warning for warning in result.warnings)


async def test_import_resolves_homonym_from_course_group_roster(session):
    """گزارش ۱۲۴۸ تنها وقتی تفکیک می‌کند که فهرست گروه دقیقاً یک هم‌نام را داشته باشد."""
    from app.models import Section, Teacher
    from app.services.import_offerings import import_workbook

    for code in ("1001", "1002"):
        session.add(
            Teacher(first_name="محمد", last_name="زارع", name="محمد زارع", code=code)
        )
    await session.commit()

    meeting = ParsedSession(
        "ت", 0, "08:00", "10:00", "both", "کلاس ۱۲۳", "H-123", "کلاس ۱۲۳", "normal"
    )
    offering = ParsedSection(
        "101", "01", "درس", 2, 0, 30, 25, "", "زارع محمد", "مدیریت", [meeting]
    )

    # فهرست گروه هر دو هم‌نام را دارد → حدس زده نمی‌شود.
    ambiguous = ParsedWorkbook("علوم انسانی یزد", "18", [offering])
    await import_workbook(session, ambiguous, group_codes={"101_01": {"1001", "1002"}})
    assert (await session.scalar(select(Section))).teacher_id is None
    await session.execute(delete(Section))
    await session.commit()

    # فهرست گروه تنها یکی را دارد → همان انتخاب می‌شود.
    resolved = ParsedWorkbook("علوم انسانی یزد", "18", [offering])
    await import_workbook(session, resolved, group_codes={"101_01": {"1002"}})
    teacher = await session.scalar(select(Teacher).where(Teacher.code == "1002"))
    assert (await session.scalar(select(Section))).teacher_id == teacher.id


def test_parse_workbook_extracts_classrooms_from_arabic_sheet(tmp_path):
    """سرتاسری: برگهٔ گلستان با «ك»/«ي» عربی، شمارهٔ کلاس را درست می‌دهد."""
    import openpyxl

    path = tmp_path / "offering.xlsx"
    sheet = openpyxl.Workbook().active
    sheet.append([
        "دانشكده درس", "دانشكده درس", "گروه آموزشي", "گروه آموزشي", "شماره و گروه درس",
        "نام درس", "کل", "ع", "ظر فيت", "ثبت نام شده", "تعداد ليست انتظار", "جنسيت",
        "نام استاد", "زمان و مكان ارائه/ امتحان", "توضيحات",
        "امكان اخذ درس توسط ساير مراكز", "حذف اضطراري",
    ])
    sheet.append([
        18, "علوم انساني يزد", 16, "مديريت", "1816001_01", "روانشناسي كار", 2, 0, 10, 1, 0,
        "مختلط", "كارگريان مروستي نجمه",
        "درس(ت): سه شنبه 12:00-14:00 مکان: دانشكده علوم انساني يزد كلاس شماره 307-انساني",
        None, "-", "امكان دارد",
    ])
    sheet.append([
        18, "علوم انساني يزد", 16, "مديريت", "1816002_01", "اقتصاد خرد", 3, 0, 40, 25, 0,
        "مختلط", "پارسائيان زهرا",
        "درس(ت): يك شنبه 14:00-16:00 مکان: دانشكده علوم انساني يزد سايت شماره 2-انساني",
        None, "-", "امكان دارد",
    ])
    sheet.parent.save(path)

    parsed = parse_workbook(str(path))
    codes = {m.room_code for s in parsed.sections for m in s.sessions}
    assert codes == {"H-307", "LAB-2"}, codes
    assert {name_key(s.teacher_name) for s in parsed.sections} == {
        name_key("کارگریان مروستی نجمه"),
        name_key("پارسائیان زهرا"),
    }


def test_parse_workbook_reads_continuation_sessions_and_col14_notes(tmp_path):
    """ردیف‌های ادامه در فایل ۱۷ ستونی جلسهٔ دوم، استاد دوم و توضیحات ستون ۱۴ را حفظ می‌کنند."""
    import openpyxl

    path = tmp_path / "offering_cont.xlsx"
    sheet = openpyxl.Workbook().active
    sheet.append([
        "دانشكده درس", "دانشكده درس", "گروه آموزشي", "گروه آموزشي", "شماره و گروه درس",
        "نام درس", "کل", "ع", "ظر فيت", "ثبت نام شده", "تعداد ليست انتظار", "جنسيت",
        "نام استاد", "زمان و مكان ارائه/ امتحان", "توضيحات",
        "امكان اخذ درس توسط ساير مراكز", "حذف اضطراري",
    ])
    sheet.append([
        18, "علوم انساني يزد", 16, "مديريت", "1816002_01", "اقتصاد خرد", 3, 0, 40, 25, 0,
        "مختلط", "پارسائيان زهرا",
        "درس(ت): يك شنبه 14:00-16:00 مکان: دانشكده علوم انساني يزد كلاس شماره 124-انساني",
        "تلفيق با گروه مدیریت بازرگانی", "-", "امكان دارد",
    ])
    # ردیف ادامه: جلسه دوم + استاد دوم
    sheet.append([
        None, None, None, None, None, None, None, None, None, None, None, None,
        "رحیمی حسین",
        "درس(ت): سه شنبه 10:00-12:00 ز مکان: دانشكده علوم انساني يزد كلاس شماره 307-انساني",
        None, None, None,
    ])
    sheet.parent.save(path)

    parsed = parse_workbook(str(path))
    assert len(parsed.sections) == 1
    sec = parsed.sections[0]
    assert len(sec.sessions) == 2
    assert [(s.day, s.start, s.parity, s.room_code) for s in sec.sessions] == [
        (1, "14:00", "both", "H-124"),
        (3, "10:00", "even", "H-307"),
    ]
    assert "تلفیق" in sec.note
    assert "رحیمی حسین" in sec.note
