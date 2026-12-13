"""حل لغوی (preemptive). هر سطح قفل می‌شود و سطح بعدی حل می‌شود."""

import os
import time
from dataclasses import dataclass, field
from typing import Callable

from ortools.sat.python import cp_model

from app.solver.goals import DEFAULT_ORDER, add_goal, goal_value
from app.solver.heuristic import greedy_solution
from app.solver.instance import Instance
from app.solver.model import build_model


@dataclass
class SolveConfig:
    seconds_per_level: float = 60.0
    total_seconds: float = 300.0
    #: 0 یعنی خودکار بر اساس تعداد هسته. یک worker برای مدل‌های بزرگ کافی نیست
    #: و سطح اول (unassigned) بدون جواب می‌ماند.
    workers: int = 0
    random_seed: int = 42
    enabled_goals: list[str] = field(default_factory=lambda: list(DEFAULT_ORDER))

    def worker_count(self) -> int:
        if self.workers and self.workers > 0:
            return self.workers
        return max(1, min(8, (os.cpu_count() or 2)))


@dataclass
class GoalAchievement:
    name: str
    #: None یعنی سطح حل نشد (زمان تمام شد). هرگز nan نگذارید:
    #: json.dumps آن را به NaN بی‌اعتبار تبدیل می‌کند و مرورگر خطا می‌دهد.
    value: float | None
    status: str


@dataclass
class SolveResult:
    placements: dict
    unassigned: list
    achievements: list
    bindings: dict
    elapsed_seconds: float

    @property
    def assigned_count(self):
        return len(self.placements)


def _greedy_hint(instance: Instance, bundle, placements: dict[str, int]) -> dict:
    """جواب حریصانه را به ارزش متغیرهای مدل تبدیل می‌کند."""
    hint: dict = {}
    for meeting in instance.meetings:
        slot_id = placements.get(meeting.key)
        if slot_id is None:
            var = bundle.unassigned.get(meeting.key)
            if var is not None:
                hint[var] = 1
            continue
        var = bundle.x.get((meeting.key, slot_id))
        if var is not None:
            hint[var] = 1
    return hint


def _placements(instance: Instance, bundle, snapshot: dict) -> dict[str, int]:
    placements = {}
    for meeting in instance.meetings:
        if snapshot.get(bundle.unassigned[meeting.key]) == 1:
            continue
        for slot_id in meeting.allowed_slots:
            var = bundle.x.get((meeting.key, slot_id))
            if var is not None and snapshot.get(var) == 1:
                placements[meeting.key] = slot_id
                break
    return placements


# اهدافی که کمینهٔ ریاضی‌شان صفر است؛ اگر جواب فعلی برایشان صفر باشد،
# بهینگی اثبات‌شده است و حل CP-SAT فقط زمان می‌برد.
ZERO_OPTIMAL_GOALS = {"unassigned", "teacher_gap", "student_days", "student_day_gaps", "student_gap"}

# معیار مقایسهٔ جواب‌های حریصانه (به ترتیب اولویت).
GREEDY_SCORE_GOALS = ("teacher_gap", "noon", "slot_preference")

# سهم بودجهٔ سطح آخرِ زنجیره چند برابر سهم معمول است (حداکثر سه برابر) تا
# بودجهٔ بلااستفادهٔ اجرا هدر نرود؛ بعد از آن سطح، چیزی قفل نمی‌شود.
LAST_LEVEL_BUDGET_FACTOR = 3.0


def _best_greedy(instance: Instance, seed: int, tries: int = 8) -> dict[str, int]:
    """بهترین جواب حریصانه میان چند seed.

    جواب حریصانه نقطهٔ شروع و مبنای «از این بدتر نشو» است؛ کیفیتش مستقیماً
    روی نتیجهٔ نهایی اثر می‌گذارد (اندازه‌گیری: teacher_gap بین ۳۶ تا ۱۲۴
    فقط با تغییر seed). هر اجرا کمتر از یک ثانیه است، پس چند بار می‌ارزد.
    """
    best = greedy_solution(instance, seed)
    if not best:
        return best
    best_score = tuple(goal_value(instance, name, best) for name in GREEDY_SCORE_GOALS)
    for offset in range(1, tries):
        candidate = greedy_solution(instance, seed + offset)
        if len(candidate) < len(best):
            continue
        score = tuple(goal_value(instance, name, candidate) for name in GREEDY_SCORE_GOALS)
        if score < best_score:
            best, best_score = candidate, score
    return best


def solve_lexicographic(
    instance: Instance,
    config: SolveConfig | None = None,
    on_progress: Callable[[dict], None] | None = None,
) -> SolveResult:
    config = config or SolveConfig()
    started = time.monotonic()

    if config.total_seconds <= 0:
        raise RuntimeError(
            "بودجهٔ زمانی صفر است، پس هیچ جواب شدنی جست‌وجو نمی‌شود. "
            "زمان حل را افزایش دهید."
        )

    bundle = build_model(instance)
    # سطوح تنبل ساخته می‌شوند: هر سطح پیش از حل خودش اضافه می‌شود تا مدل
    # سطح اول با ~۹۰۰ هزار قیدِ سطوح بعدی سنگین نشود.
    enabled = list(config.enabled_goals)
    active = enabled

    achievements = []
    bindings = {}
    snapshot = None
    # جواب اولیهٔ حریصانه. سه کار می‌کند:
    #   ۱) hint برای CP-SAT؛
    #   ۲) مبنای قید «از این بدتر نشو» برای هر سطح؛
    #   ۳) اگر همهٔ جلسه‌ها جا شوند، سطح «unassigned» قطعاً بهینه است و
    #      نیازی به کمینه‌سازی ندارد.
    greedy = _best_greedy(instance, config.random_seed)
    current = dict(greedy)
    hint = _greedy_hint(instance, bundle, greedy)

    for index, name in enumerate(active):
        remaining = config.total_seconds - (time.monotonic() - started)
        if remaining <= 1:
            achievements.append(GoalAchievement(name, None, "skipped"))
            continue
        # سطح آخرِ زنجیره می‌تواند تا سه برابر سهم معمول بودجه بگیرد: نتیجه‌اش
        # بعد از خودش چیزی را محدود نمی‌کند و بودجهٔ استفاده‌نشده هدر نمی‌رود.
        # (حد بالا هرگز از بودجهٔ باقی‌ماندهٔ کل اجرا بیشتر نمی‌شود.)
        if index == len(active) - 1:
            budget = max(1.0, min(remaining, config.seconds_per_level * LAST_LEVEL_BUDGET_FACTOR))
        else:
            budget = max(1.0, min(config.seconds_per_level, remaining))

        expr = add_goal(instance, bundle, name)
        if not isinstance(expr, cp_model.LinearExpr):
            # هدف ثابت (مثلاً هیچ جلسهٔ مجاز ظهری وجود ندارد)
            achievements.append(GoalAchievement(name, float(expr), "optimal"))
            bindings[name] = int(expr)
            continue

        baseline = goal_value(instance, name, current)

        # ۱) سطح «unassigned» وقتی جواب حریصانه همه را جا داده: بهینگی ۰
        #    با شاهد اثبات‌شده است. حلِ CP-SAT در این حالت فقط یک تخصیص
        #    دلخواه برمی‌گرداند (objective وجود ندارد) و همان جوابِ بی‌کیفیت
        #    مبنای سطوح بعدی می‌شود؛ پس اصلاً حل نمی‌کنیم.
        # ۲) هدفی که در جواب فعلی صفر است و کمینهٔ ریاضی‌اش صفر است.
        provably_zero = baseline == 0 and name in ZERO_OPTIMAL_GOALS
        if provably_zero:
            bundle.model.Add(expr <= 0)
            achievements.append(GoalAchievement(name, 0.0, "optimal"))
            bindings[name] = 0
            continue

        bundle.model.Add(expr <= baseline)
        bundle.model.Minimize(expr)
        # ClearHints اجباری است: AddHint انباشته می‌شود و CP-SAT
        # خطای duplicate variables می‌دهد (MODEL_INVALID).
        bundle.model.ClearHints()
        for var, value in (snapshot or hint).items():
            bundle.model.AddHint(var, value)

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = budget
        solver.parameters.num_workers = config.worker_count()
        solver.parameters.random_seed = config.random_seed
        if on_progress:
            on_progress({"stage": "solving", "level": name, "level_index": index,
                         "levels_total": len(active)})
        status = solver.Solve(bundle.model)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            # سطح اول تعیین‌کننده است: بدون آن هیچ قیدی روی تخصیص‌نیافته‌ها
            # وجود ندارد و سطوح بعدی با «همه را تخصیص نده» به جواب چرند می‌رسند.
            if index == 0 and not greedy:
                raise RuntimeError(
                    "در زمان داده‌شده هیچ جواب شدنی پیدا نشد. "
                    "زمان حل را افزایش دهید یا precheck را ببینید."
                )
            # این سطح قفل نمی‌شود، پس سطوح بعدی می‌توانند آن را فدا کنند.
            # به همین دلیل از این‌جا به بعد متوقف می‌شویم: ادامه دادن با
            # اولویت‌های بازمانده، گزارش دروغین «بهینه» می‌سازد.
            achievements.append(GoalAchievement(name, None, "timeout"))
            for later in active[index + 1 :]:
                achievements.append(GoalAchievement(later, None, "skipped"))
            break

        value = int(round(solver.ObjectiveValue()))
        bindings[name] = value
        achievements.append(
            GoalAchievement(name, float(value), "optimal" if status == cp_model.OPTIMAL else "feasible")
        )
        # هدف بهینه‌شده قفل می‌شود تا سطح بعدی آن را خراب نکند. برای سطح
        # «feasible» (بودجه تمام شد) قفل سخت گیر می‌کند و ممکن است سطح بعدی
        # را ناشدنی کند؛ در آن حالت هم با بهترین مقدار یافت‌شده قفل می‌کنیم
        # تا هرگز بدتر نشود.
        bundle.model.Add(expr <= value)
        # عکس لحظه‌ای: هم hint سطح بعد، هم مبنای استخراج نهایی (حل مجدد لازم نیست)
        snapshot = {var: solver.Value(var) for var in bundle.x.values()}
        snapshot.update({var: solver.Value(var) for var in bundle.unassigned.values()})
        current = _placements(instance, bundle, snapshot)

    if snapshot is None:
        # هیچ سطحی حل نشد (همه با شاهد صفر ثابت شدند): جواب حریصانه خودش
        # یک برنامهٔ کامل و معتبر است.
        if not current:
            raise RuntimeError(
                "در زمان داده‌شده هیچ جواب شدنی پیدا نشد. "
                "زمان حل را افزایش دهید یا precheck را ببینید."
            )
        placements = dict(current)
        unassigned = [meeting.key for meeting in instance.meetings if meeting.key not in placements]
    else:
        placements = {}
        unassigned = []
        for meeting in instance.meetings:
            if snapshot[bundle.unassigned[meeting.key]] == 1:
                unassigned.append(meeting.key)
                continue
            for slot_id in meeting.allowed_slots:
                var = bundle.x.get((meeting.key, slot_id))
                if var is not None and snapshot[var] == 1:
                    placements[meeting.key] = slot_id
                    break

    return SolveResult(
        placements=placements,
        unassigned=unassigned,
        achievements=achievements,
        bindings=bindings,
        elapsed_seconds=time.monotonic() - started,
    )
