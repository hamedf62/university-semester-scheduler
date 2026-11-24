"""سطوح هدف باید تنبل ساخته شوند، نه همه در ابتدا.

رگرسیون: ساخت هم‌زمان هفت سطح روی دادهٔ بزرگ ~۹۰۰ هزار قید می‌ساخت و
سطح اول (مهم‌ترین) را از بودجهٔ زمانی بیرون می‌انداخت، طوری که حل با
«هیچ جواب شدنی پیدا نشد» شکست می‌خورد.
"""

import time

from app.solver.goals import DEFAULT_ORDER, add_goal, add_goals
from app.solver.instance import Instance, Meeting, Room, Slot
from app.solver.model import build_model
from app.solver.solve import SolveConfig, solve_lexicographic

SLOTS = tuple(Slot(id=i + 1, day=i // 6, ordinal=i % 6) for i in range(36))
ROOMS = (Room(id=1, code="A", kind="normal", capacity=40),)


def _instance(n: int, degree: str = "bachelor", teacher_span: int = 40) -> Instance:
    meetings = []
    for i in range(n):
        meetings.append(
            Meeting(
                key=f"{i}#0",
                section_id=i,
                meeting_index=0,
                course_id=i,
                course_name=f"درس {i}",
                section_code="01",
                teacher_id=1000 + (i % teacher_span),
                teacher_name=f"استاد {i % teacher_span}",
                room_kind="normal",
                population=20,
                group_ids=(i,),
                group_names=(f"گروه {i}",),
                allowed_slots=tuple(s.id for s in SLOTS),
                weeks=(0, 1),
                degree=degree,
            )
        )
    return Instance(
        meetings=tuple(meetings),
        slots=SLOTS,
        rooms=ROOMS,
        group_population={i: 20 for i in range(n)},
    )


def _model_size(goals):
    instance = _instance(60)
    bundle = build_model(instance)
    add_goals(instance, bundle, goals)
    proto = bundle.model.Proto()
    return len(proto.variables), len(proto.constraints)


def test_only_the_first_level_is_built_before_solving():
    """اگر همه سطوح از پیش ساخته شوند، اندازهٔ مدل با تعداد سطوح رشد می‌کند."""
    baseline_vars, baseline_cts = _model_size(["unassigned"])
    all_vars, all_cts = _model_size(DEFAULT_ORDER)

    assert all_cts > baseline_cts * 2, (
        "ساخت هم‌زمان سطوح باید به‌طور محسوس مدل را بزرگ‌تر کند؛ "
        "اگر نه، این تست دیگر رگرسیون را نمی‌گیرد"
    )


def test_add_goal_builds_one_level_and_is_additive():
    instance = _instance(30)
    bundle = build_model(instance)
    before = len(bundle.model.Proto().constraints)

    expr = add_goal(instance, bundle, "teacher_gap")
    after_gap = len(bundle.model.Proto().constraints)
    assert after_gap > before
    assert expr is not None

    add_goal(instance, bundle, "student_days")
    assert len(bundle.model.Proto().constraints) > after_gap


def test_unknown_goal_is_rejected():
    instance = _instance(5)
    bundle = build_model(instance)
    try:
        add_goal(instance, bundle, "not_a_goal")
    except ValueError as exc:
        assert "not_a_goal" in str(exc)
    else:
        raise AssertionError("هدف ناشناخته باید ValueError بدهد")


def test_solves_when_budget_is_tighter_than_full_goal_construction():
    """با ساخت تنبل، حتی بودجهٔ کم باید سطح اول را حل کند."""
    # ۱۲۰ جلسهٔ هر‌دو‌هفته روی ۳۶ بازه: با یک کلاس فقط ۳۶ جلسه جا می‌شود،
    # پس به‌ازای هر ۳۶ جلسه یک کلاس لازم است.
    n = 120
    rooms = tuple(
        Room(id=i + 1, code=f"R{i}", kind="normal", capacity=40) for i in range(4)
    )
    base = _instance(n)
    instance = Instance(
        meetings=base.meetings, slots=base.slots, rooms=rooms,
        group_population=base.group_population,
    )
    result = solve_lexicographic(
        instance,
        SolveConfig(seconds_per_level=3, total_seconds=21, enabled_goals=["unassigned"]),
    )
    assert result.assigned_count == n
    assert result.bindings["unassigned"] == 0


def test_goals_are_built_one_level_at_a_time(monkeypatch):
    """هر سطح درست پیش از حل خودش ساخته می‌شود، نه همه در ابتدا.

    این تست رگرسیون واقعی را می‌گیرد: با ساخت پیش‌دستانهٔ همهٔ سطوح،
    نخستین فراخوانی add_goal مدلی می‌دید که از قبل با شش سطح دیگر
    سنگین شده بود.
    """
    import app.solver.solve as solve_module
    from app.solver.model import build_model

    instance = _instance(10)
    base_constraints = len(build_model(instance).model.Proto().constraints)

    observed: list[int] = []
    real_add_goal = solve_module.add_goal

    def spy(inst, bundle, name):
        # اندازهٔ مدل *پیش از* افزودن این سطح
        observed.append(len(bundle.model.Proto().constraints))
        return real_add_goal(inst, bundle, name)

    monkeypatch.setattr(solve_module, "add_goal", spy)

    solve_lexicographic(
        instance,
        SolveConfig(seconds_per_level=2, total_seconds=60, enabled_goals=list(DEFAULT_ORDER)),
    )

    assert len(observed) == len(DEFAULT_ORDER), observed
    # نخستین سطح باید مدل دست‌نخورده را ببیند
    assert observed[0] == base_constraints, (
        f"پیش از سطح اول مدل {observed[0] - base_constraints} قید اضافی داشت؛ "
        "سطوح باید تنبل ساخته شوند"
    )
    # و هر سطح بعدی فقط وقتی ساخته می‌شود که سطح قبلی اضافه شده باشد
    assert all(later >= earlier for earlier, later in zip(observed, observed[1:])), observed