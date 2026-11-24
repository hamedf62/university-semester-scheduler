"""حل لغوی (preemptive). هر سطح قفل می‌شود و سطح بعدی حل می‌شود."""

import os
import time
from dataclasses import dataclass, field
from typing import Callable

from ortools.sat.python import cp_model

from app.solver.goals import DEFAULT_ORDER, add_goals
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
    add_goals(instance, bundle, config.enabled_goals)
    active = [(n, e) for n, e in bundle.goals if isinstance(e, cp_model.LinearExpr)]

    achievements = []
    bindings = {}
    snapshot = None

    for index, (name, expr) in enumerate(active):
        remaining = config.total_seconds - (time.monotonic() - started)
        if remaining <= 1:
            achievements.append(GoalAchievement(name, None, "skipped"))
            continue
        budget = max(1.0, min(config.seconds_per_level, remaining))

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
            achievements.append(GoalAchievement(name, None, "timeout"))
            continue

        value = int(round(solver.ObjectiveValue()))
        bindings[name] = value
        achievements.append(
            GoalAchievement(name, float(value), "optimal" if status == cp_model.OPTIMAL else "feasible")
        )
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
