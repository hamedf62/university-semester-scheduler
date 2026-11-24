"""الگوی جلسات یک بخش درسی در چرخهٔ دو هفته.

یک منبع حقیقت برای حل‌کننده، گزارش و خروجی Excel؛ اگر این سه جداگانه
محاسبه کنند، برچسب هفته در گزارش با واقعیت جلسه نمی‌خواند.
"""

from app.models.enums import PARITY_WEEKS, WeekParity, meetings_per_cycle

WEEK_LABELS = {
    (0, 1): "هر دو هفته",
    (0,): "هفتهٔ فرد",
    (1,): "هفتهٔ زوج",
}


def meeting_weeks(
    units: int,
    meetings_override: int | None = None,
    week_parity: str | WeekParity = WeekParity.BOTH,
) -> list[tuple[int, ...]]:
    """هفته‌های هر جلسه از یک بخش.

    قاعده: هر واحد یک جلسهٔ ۲ ساعته در چرخهٔ دو هفته. جلسه‌های «هر دو هفته»
    دو واحد-جلسه و جلسه‌های تک‌هفته یک واحد-جلسه می‌شمارند، پس:
    ۱ واحد → ۱ جلسهٔ فرد، ۲ واحد → ۱ جلسهٔ هر دو هفته، ۳ واحد → ۱+۱، ...
    """
    if isinstance(week_parity, str):
        parity = WeekParity(week_parity)
    else:
        parity = week_parity

    if meetings_override:
        n_both, n_alt = meetings_override // 2, meetings_override % 2
        if not n_both and not n_alt:
            n_both = 1
    else:
        n_both, n_alt = meetings_per_cycle(max(1, int(units or 1)))

    pattern = [(0, 1)] * n_both + [(0,)] * n_alt
    if not pattern:
        pattern = [(0, 1)]

    if parity is WeekParity.BOTH:
        return pattern
    return [PARITY_WEEKS[parity]] * len(pattern)


def week_label(weeks: tuple[int, ...]) -> str:
    return WEEK_LABELS.get(tuple(sorted(weeks)), "هر دو هفته")


def session_equivalents(weeks_list: list[tuple[int, ...]]) -> int:
    """تعداد جلسه‌های واقعی در چرخهٔ دو هفته (۲ برای هر-دو-هفته، ۱ برای تک‌هفته)."""
    return sum(2 if len(w) == 2 else 1 for w in weeks_list)