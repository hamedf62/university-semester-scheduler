"""تبدیل متن آزاد فارسی به پنجره‌های دسترسی."""

import re

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

SLOT_HOURS = [(8, 10), (10, 12), (12, 14), (14, 16), (16, 18), (18, 20)]

DAYS = {
    "شنبه": 0, "یکشنبه": 1, "یک‌شنبه": 1, "دوشنبه": 2, "دو‌شنبه": 2,
    "سه‌شنبه": 3, "سه شنبه": 3, "چهارشنبه": 4, "چهار‌شنبه": 4,
    "پنجشنبه": 5, "پنج‌شنبه": 5, "پنج شنبه": 5, "جمعه": 6,
}
DAY_PATTERN = "|".join(sorted(DAYS, key=len, reverse=True))

_NORMALIZE = [
    (r"[ي]", "ی"), (r"[ك]", "ک"), (r"\u200c", " "),
    (r"\bساعت\b", " "), (r"\bاز\b", " "), (r"\bتا\b", " "), (r"\bالی\b", " "),
    (r"\bصبح\b", " "), (r"\bبعد\s*از\s*ظهر\b", " "), (r"\bها\b", ""),
]


def normalize(text: str) -> str:
    out = str(text).translate(FA_DIGITS)
    for pattern, replacement in _NORMALIZE:
        out = re.sub(pattern, replacement, out)
    return out


def slots_for_window(start_hour: int, end_hour: int) -> list[int]:
    return [
        index
        for index, (slot_start, slot_end) in enumerate(SLOT_HOURS)
        if slot_start >= start_hour and slot_end <= end_hour
    ]


def _segments(chunk: str):
    matches = list(re.finditer(DAY_PATTERN, chunk))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(chunk)
        yield DAYS[match.group(0)], chunk[match.end():end]


def parse_availability(text: str) -> list[dict]:
    windows = set()
    for chunk in re.split(r"[،,;؛\n]+", normalize(text)):
        chunk = chunk.strip()
        if not chunk:
            continue

        resolved = []
        pending = []
        for day, segment in _segments(chunk):
            numbers = re.findall(r"\d{1,2}(?::\d{2})?", segment)
            if len(numbers) >= 2:
                for carried in pending:
                    resolved.append((carried, numbers))
                pending = []
                resolved.append((day, numbers))
            else:
                pending.append(day)
        if pending and resolved:
            for carried in pending:
                resolved.append((carried, list(resolved[-1][1])))

        for day, numbers in resolved:
            start_hour = int(numbers[0].split(":")[0])
            end_hour = int(numbers[1].split(":")[0])
            if end_hour <= start_hour:
                continue
            picked = slots_for_window(start_hour, end_hour)
            if picked:
                windows.add((day, picked[0], picked[-1]))

    return [
        {"day_of_week": day, "start_ordinal": start, "end_ordinal": end}
        for day, start, end in sorted(windows)
    ]
