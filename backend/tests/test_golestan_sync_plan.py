"""همگام‌سازی اساتید با گلستان: نام نمایشی و ایدمپوتنت بودن.

باگ واقعی: گاردی که اندازهٔ تغییر را می‌سنجید، بازسازیِ `name` را از اجزای
قدیمیِ رکورد رد نمی‌کرد و استادِ نگه‌دارنده به «گروه آموزشی اساتید گروه
آموزشی» تبدیل می‌شد؛ چون نام هر بار دوباره ساخته می‌شد، هر همگام‌سازی بعدی
هم «۱۱۰ به‌روزرسانی» الکی گزارش می‌کرد.
"""

from app.models import Teacher
from app.services.golestan import GolestanTeacher, _changes_for, plan_sync


def _teacher(**kwargs) -> Teacher:
    base = {
        "first_name": "مهدیه",
        "last_name": "آرام",
        "name": "مهدیه آرام",
        "code": "1001",
        "is_active": True,
        "max_sessions_per_week": 20,
    }
    base.update(kwargs)
    return Teacher(**base)


def _row(**kwargs) -> GolestanTeacher:
    """`name` در این کلاس property است و از نام/نام خانوادگی ساخته می‌شود."""
    base = {"code": "1001", "first_name": "مهدیه", "last_name": "آرام"}
    base.update(kwargs)
    return GolestanTeacher(**base)


def test_identical_teacher_yields_no_changes():
    assert _changes_for(_teacher(), _row()) == {}


def test_given_name_change_updates_name():
    changes = _changes_for(_teacher(), _row(first_name="مهدی"))
    assert changes["first_name"] == "مهدی"
    assert changes["name"] == "مهدی آرام"


def test_placeholder_student_group_row_is_left_alone():
    """ردیف نگه‌دارندهٔ «اساتید گروه آموزشی» نامش را از دست نمی‌دهد."""
    teacher = _teacher(
        first_name="گروه آموزشی", last_name="اساتید", name="اساتید گروه آموزشی", code="991210"
    )
    row = _row(code="991210", first_name="", last_name="اساتید گروه آموزشی")
    # نام نمایشی همان است و اجزای نام هم همان شخص را می‌سازند → هیچ تغییری.
    assert _changes_for(teacher, row) == {}


def test_placeholder_with_scrambled_parts_keeps_display_name():
    """اجزای جابه‌جا نام نمایشی را خراب نمی‌کنند (باگ «گروه آموزشی اساتید…»)."""
    teacher = _teacher(
        first_name="اساتید", last_name="گروه آموزشی", name="اساتید گروه آموزشی", code="991210"
    )
    row = _row(code="991210", first_name="", last_name="اساتید گروه آموزشی")
    changes = _changes_for(teacher, row)
    assert changes.get("name", "اساتید گروه آموزشی") == "اساتید گروه آموزشی"
    assert changes.get("name") != "گروه آموزشی اساتید گروه آموزشی"


def test_repeated_sync_is_idempotent():
    """اعمال تغییر و برنامه‌ریزی دوباره، بار دوم هیچ تغییری نمی‌دهد."""
    teacher = _teacher()
    for field, value in _changes_for(teacher, _row(first_name="مهدی")).items():
        setattr(teacher, field, value)
    second = plan_sync([teacher], [_row(first_name="مهدی")])
    assert second.updates == [] and len(second.unchanged) == 1


def test_other_fields_still_sync():
    changes = _changes_for(_teacher(national_code=None), _row(national_code="4431600779"))
    assert changes == {"national_code": "4431600779"}
