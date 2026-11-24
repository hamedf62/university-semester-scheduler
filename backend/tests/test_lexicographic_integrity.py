"""وقتی یک سطح زمان‌بندی می‌شود، سطوح بعدی نباید اولویت بالاتر را فدا کنند."""

from app.solver.goals import DEFAULT_ORDER
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.solve import SolveConfig, solve_lexicographic

SLOTS = tuple(Slot(id=i + 1, day=i // 6, ordinal=i % 6) for i in range(36))
ROOMS = tuple(Room(id=i + 1, code=f"R{i}", kind="normal", capacity=40) for i in range(4))


def _instance(n: int) -> Instance:
    meetings = tuple(
        Meeting(
            key=f"{i}#0", section_id=i, meeting_index=0, course_id=i,
            course_name=f"درس {i}", section_code="01", teacher_id=1000 + (i % 8),
            teacher_name=f"استاد {i % 8}", room_kind="normal", population=20,
            group_ids=(i,), group_names=(f"گروه {i}",),
            allowed_slots=tuple(s.id for s in SLOTS), weeks=(0, 1), degree="bachelor",
        )
        for i in range(n)
    )
    return Instance(
        meetings=meetings, slots=SLOTS, rooms=ROOMS,
        group_population={i: 20 for i in range(n)},
    )


def test_chain_stops_after_a_timed_out_level():
    """سطوح پایین‌تر نباید گزارش شوند وقتی سطح بالاتر قفل نشده است."""
    instance = _instance(60)
    # بودجهٔ ناکافی برای سطوح میانی
    result = solve_lexicographic(
        instance,
        SolveConfig(seconds_per_level=0.2, total_seconds=60, enabled_goals=list(DEFAULT_ORDER)),
    )
    statuses = [a.status for a in result.achievements]
    assert "timeout" in statuses or len(statuses) == len(DEFAULT_ORDER)

    timed_out = [i for i, s in enumerate(statuses) if s == "timeout"]
    if timed_out:
        first = timed_out[0]
        # بعد از نخستین timeout هیچ سطحی نباید «optimal»/«feasible» باشد
        assert all(s in ("skipped", "timeout") for s in statuses[first + 1 :]), statuses
        # اگر سطحِ ناموفق آخرین سطح نباشد، سطوح بعدی باید «skipped» باشند
        if first < len(statuses) - 1:
            assert "skipped" in statuses[first + 1 :], statuses


def test_all_levels_reported_exactly_once():
    """هیچ سطحی نباید حذف یا تکرار شود، حتی وقتی زنجیره قطع می‌شود."""
    instance = _instance(20)
    result = solve_lexicographic(
        instance, SolveConfig(seconds_per_level=0.3, total_seconds=60)
    )
    names = [a.name for a in result.achievements]
    assert names == DEFAULT_ORDER