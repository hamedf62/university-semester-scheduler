from datetime import date, timedelta

import pytest

from app.utils.jalali import from_jalali, jalali_weekday_index, to_jalali


def test_known_anchors():
    assert from_jalali("1404/07/01") == date(2025, 9, 23)
    assert from_jalali("1405/01/01") == date(2026, 3, 21)
    assert to_jalali(date(2025, 9, 23)) == "1404/07/01"


def test_round_trip_two_years():
    current = date(2024, 1, 1)
    for _ in range(731):
        assert from_jalali(to_jalali(current)) == current
        current += timedelta(days=1)


def test_dash_separator():
    assert from_jalali("1404-07-01") == from_jalali("1404/07/01")


def test_weekday_index_zero_is_saturday():
    assert jalali_weekday_index(date(2026, 3, 21)) == 0


def test_invalid_raises():
    with pytest.raises(ValueError):
        from_jalali("1404/13/40")
