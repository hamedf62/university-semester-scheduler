"""حل لغوی (preemptive). هر سطح قفل می‌شود و سطح بعدی حل می‌شود."""

import os
import time
from dataclasses import dataclass, field
from typing import Callable

from ortools.sat.python import cp_model

from app.solver.goals import DEFAULT_ORDER, add_goal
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


def solve_lexicographic(
    instance: Instance,
    config: SolveConfig | None = None,
    on_progress: Callable[[dict], None] | None = None,
) -> SolveResult:
    config = config or SolveConfig()
    started = time.monotonic()

    bundle = build_model(instance)
    # سطوح تنبل ساخته می‌شوند: هر سطح پیش از حل خودش اضافه می‌شود تا مدل
    # سطح اول با ~۹۰۰ هزار قیدِ سطوح بعدی سنگین نشود.
    enabled = list(config.enabled_goals)
    active = enabled

    achievements = []
    bindings = {}
    snapshot = None

    for index, name in enumerate(active):
        remaining = config.total_seconds - (time.monotonic() - started)
        if remaining <= 1:
            achievements.append(GoalAchievement(name, None, "skipped"))
            continue
        budget = max(1.0, min(config.seconds_per_level, remaining))

        expr = add_goal(instance, bundle, name)
        if not isinstance(expr, cp_model.LinearExpr):
            # هدف ثابت (مثلاً هیچ جلسهٔ مجاز ظهری وجود ندارد)
            achievements.append(GoalAchievement(name, float(expr), "optimal"))
            bindings[name] = int(expr)
            continue

        bundle.model.Minimize(expr)
        # ClearHints اجباری است: AddHint انباشته می‌شود و CP-SAT
        # خطای duplicate variables می‌دهد (MODEL_INVALID).
        bundle.model.ClearHints()
        if snapshot:
            for var, value in snapshot.items():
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
            if index == 0:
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

    if snapshot is None:
        raise RuntimeError(
            "در زمان داده‌شده هیچ جواب شدنی پیدا نشد. "
            "زمان حل را افزایش دهید یا precheck را ببینید."
        )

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
