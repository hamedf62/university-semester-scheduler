from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.solver.goals import DEFAULT_ORDER


def _valid_order(goals: list[str]) -> list[str]:
    if goals[:1] != ['unassigned'] or len(goals) != len(set(goals)) or set(goals) - set(DEFAULT_ORDER):
        raise ValueError('هدف پوشش باید اول باشد؛ اهداف باید معتبر و یکتا باشند.')
    return goals


GoalOrder = Annotated[list[str], AfterValidator(_valid_order)]


class PlanningPolicy(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled_goals: GoalOrder = Field(default_factory=lambda: list(DEFAULT_ORDER))
    max_sessions_per_day_per_section: int = Field(default=1, ge=1, le=6)
    minimize_room_waste: bool = True


HARD_CONSTRAINTS = [
    {'code': code, 'label': label, 'source': source}
    for code, label, source in (
        ('teacher_hours', 'ساعات حضور استاد', 'حضور ترمی استاد'),
        ('teacher_qualification', 'استاد مجاز درس', 'دروس استاد در ترم'),
        ('teacher_conflict', 'عدم تداخل استاد', 'جلسات استاد در هفتهٔ مشترک'),
        ('room_conflict', 'عدم تداخل کلاس', 'جلسات کلاس در هفتهٔ مشترک'),
        ('group_conflict', 'عدم تداخل گروه دانشجویی', 'گروه‌های متصل به بخش'),
        ('room_availability', 'فعال بودن و تعطیل نبودن کلاس', 'منابع ترم و تعطیلی کلاس'),
        ('room_kind', 'کاربری کلاس', 'بخش، ارائهٔ ترمی و درس پایه'),
        ('room_capacity', 'ظرفیت کافی', 'ظرفیت کلاس و جمعیت بخش'),
        ('group_days', 'روزهای مجاز گروه', 'گروه دانشجویی'),
        ('teacher_load', 'سقف هفتگی استاد', 'اساتید پروژه یا پروندهٔ استاد'),
        ('section_daily_limit', 'سقف روزانهٔ بخش', 'سیاست پروژه'),
    )
]
