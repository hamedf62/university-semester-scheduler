from app.services.availability_parser import parse_availability


def test_single_window():
    assert parse_availability("یکشنبه‌ها ساعت ۱۲ تا ۱۴") == [
        {"day_of_week": 1, "start_ordinal": 2, "end_ordinal": 2}
    ]


def test_multi_line():
    text = "یکشنبه‌ها ۱۲ تا ۲۰\nدوشنبه‌ها ۱۸ تا ۲۰\nچهارشنبه‌ها از ۸ تا ۲۰"
    assert parse_availability(text) == [
        {"day_of_week": 1, "start_ordinal": 2, "end_ordinal": 5},
        {"day_of_week": 2, "start_ordinal": 5, "end_ordinal": 5},
        {"day_of_week": 4, "start_ordinal": 0, "end_ordinal": 5},
    ]


def test_comma_and_newline_equivalent():
    comma = "یکشنبه‌ها ۱۲ تا ۲۰، دوشنبه‌ها ۱۸ تا ۲۰"
    assert parse_availability(comma) == parse_availability(comma.replace("، ", "\n"))


def test_day_list_shares_window():
    parsed = parse_availability("شنبه و دوشنبه ۸ تا ۱۲")
    assert {row["day_of_week"] for row in parsed} == {0, 2}
    assert all(row["start_ordinal"] == 0 and row["end_ordinal"] == 1 for row in parsed)


def test_two_windows_one_line():
    parsed = parse_availability("شنبه ۸ تا ۱۲ و یکشنبه ۱۴ تا ۲۰")
    assert parsed[0]["end_ordinal"] == 1
    assert parsed[1]["start_ordinal"] == 3


def test_partial_slot_rejected():
    assert parse_availability("یکشنبه‌ها ۱۲ تا ۱۳") == []


def test_chaharshanbe_not_confused_with_shanbe():
    parsed = parse_availability("چهارشنبه‌ها ۸ تا ۲۰")
    assert parsed[0]["day_of_week"] == 4


def test_empty_text():
    assert parse_availability("") == []
    assert parse_availability("سلام خوبی") == []
