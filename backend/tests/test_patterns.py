import pytest

from app.services.patterns import meeting_weeks, session_equivalents, week_label


@pytest.mark.parametrize(
    "units,meetings,equivalents",
    [(1, 1, 1), (2, 1, 2), (3, 2, 3), (4, 2, 4), (5, 3, 5)],
)
def test_units_map_to_sessions(units, meetings, equivalents):
    """هر واحد = یک جلسهٔ ۲ ساعته در چرخهٔ دو هفته."""
    pattern = meeting_weeks(units)
    assert len(pattern) == meetings
    assert session_equivalents(pattern) == equivalents


def test_parity_override_applies_to_every_meeting():
    assert meeting_weeks(3, None, "odd") == [(0,), (0,)]
    assert meeting_weeks(3, None, "even") == [(1,), (1,)]


def test_both_keeps_natural_pattern():
    assert meeting_weeks(3, None, "both") == [(0, 1), (0,)]


def test_override_wins():
    assert meeting_weeks(5, 3) == [(0, 1), (0,)]


def test_labels():
    assert week_label((0, 1)) == "هر دو هفته"
    assert week_label((0,)) == "هفتهٔ فرد"
    assert week_label((1,)) == "هفتهٔ زوج"


def test_zero_and_none_are_safe():
    assert meeting_weeks(0) == [(0,)]
    assert meeting_weeks(None) == [(0,)]