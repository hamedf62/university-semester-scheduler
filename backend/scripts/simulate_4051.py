"""شبیه‌سازی و مقایسهٔ برنامه‌ریزی از ابتدای نیمسال ۱۴۰۵-۱ (۴۰۵۱) با داده‌های واقعی فایل گلستان.

اجرای امن بدون تغییر دادن پایگاه‌دادهٔ اصلی (`sqlite+aiosqlite:///:memory:`):
    cd backend && uv run python -m scripts.simulate_4051 /path/to/4051.xlsx
"""

from __future__ import annotations

import argparse
import asyncio
import math
import time
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import SQLModel, select

from app.models import (
    Course,
    Project,
    Section,
    Teacher,
    TeacherAvailability,
    TeacherCourse,
    TimeSlot,
)
from app.services.import_offerings import SLOT_TIMES, import_workbook, normalise, parse_workbook
from app.services.instance_builder import build_instance
from app.services.room_kinds import seed_room_kinds
from app.services.sections_from_cohorts import balanced_group_sizes
from app.solver.metrics import compute_metrics
from app.solver.rooms import match_rooms
from app.solver.solve import SolveConfig, solve_lexicographic
from app.solver.validate import BLOCKING, validate

DEFAULT_XLSX = "/Users/hamed/.gemini/antigravity/brain/6ab582c3-c595-4f34-bb3e-0783193fac5e/.user_uploaded/media_1797312274035_d9183149.xlsx"


def _slot_ordinal(start: str) -> int | None:
    for idx, (s_start, _) in enumerate(SLOT_TIMES):
        if s_start == start:
            return idx
    # تقریب به نزدیک‌ترین بازهٔ استاندارد ۲ ساعته برای گزارش baseline دانشگاه
    try:
        hour = int(start.split(":")[0])
    except ValueError:
        return None
    if hour < 10:
        return 0
    if hour < 12:
        return 1
    if hour < 14:
        return 2
    if hour < 16:
        return 3
    if hour < 18:
        return 4
    return 5


def _analyze_university_baseline(parsed):
    """سنجش کیفیت برنامهٔ فعلی دانشگاه در فایل ۴۰۵۱ و شناسایی خوشه‌های تلفیقی."""
    # خوشه‌های تلفیقی: (نام نرمال‌شدهٔ استاد، روز، ساعت شروع، نوع/هفته یا کد اتاق)
    t_slot_week = defaultdict(list)
    non_class = 0
    zero_reg = 0
    no_sessions = 0
    no_teacher = 0
    gt45 = 0
    gt50 = 0
    room_peak = Counter()

    teacher_days = defaultdict(set)
    teacher_presence_slots = defaultdict(set)
    noon_count = 0
    total_sessions_in_file = 0

    for sec in parsed.sections:
        is_nc = any(
            w in normalise(sec.course_name)
            for w in ("پایان نامه", "رساله", "کارآموزی", "کارورزی", "امتحان جامع")
        )
        if is_nc:
            non_class += 1
        if sec.registered == 0:
            zero_reg += 1
        if not sec.sessions:
            no_sessions += 1
        if not sec.teacher_name:
            no_teacher += 1
        if sec.registered > 45 and sec.sessions:
            gt45 += 1
        if sec.registered > 50 and sec.sessions:
            gt50 += 1

        if not sec.sessions or is_nc or sec.registered == 0:
            continue

        for ss in sec.sessions:
            total_sessions_in_file += 1
            ordinal = _slot_ordinal(ss.start)
            if ordinal == 2:
                noon_count += 1
            weeks = (0,) if ss.parity == "odd" else ((1,) if ss.parity == "even" else (0, 1))
            if ss.room_code != "ONLINE":
                for w in weeks:
                    room_peak[(ss.day, ordinal, w)] += 1
            if sec.teacher_name and ordinal is not None:
                teacher_days[sec.teacher_name].add(ss.day)
                for w in weeks:
                    teacher_presence_slots[(sec.teacher_name, ss.day, w)].add(ordinal)
                    t_slot_week[(sec.teacher_name, ss.day, ss.start, w)].append(
                        (f"{sec.course_code}_{sec.section_code}", ss.room_code, sec.registered)
                    )

    teacher_gap_hours = 0.0
    for (_t, _day, _wk), ordinals in teacher_presence_slots.items():
        if len(ordinals) >= 2:
            lo, hi = min(ordinals), max(ordinals)
            missing = sum(1 for o in range(lo + 1, hi) if o not in ordinals)
            teacher_gap_hours += missing * 2.0
    # میانگین چرخهٔ ۲ هفته مثل metrics.py
    teacher_gap_hours = round(teacher_gap_hours / 2, 2)

    # یافتن خوشه‌های تلفیقی (اتحاد یا هم‌بند کردن بخش‌هایی که استاد+زمان+کلاس مشترک دارند)
    # گراف هم‌ارزی روی key بخش‌ها:
    parent: dict[str, str] = {}

    def find(u: str) -> str:
        while parent.get(u, u) != u:
            parent[u] = parent.get(parent[u], parent[u])
            u = parent[u]
        return u

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    true_conflicts = []
    talfigh_edges = 0
    for key, entries in t_slot_week.items():
        if len(entries) <= 1:
            continue
        by_room = defaultdict(list)
        for sec_key, rcode, reg in entries:
            by_room[rcode].append((sec_key, reg))
        if len(by_room) > 1:
            true_conflicts.append((key, entries))
        for rcode, group in by_room.items():
            if len(group) > 1:
                base_k = group[0][0]
                for other_k, _ in group[1:]:
                    union(base_k, other_k)
                    talfigh_edges += 1

    clusters = defaultdict(list)
    for sec in parsed.sections:
        k = f"{sec.course_code}_{sec.section_code}"
        clusters[find(k)].append(k)
    multi_clusters = [v for v in clusters.values() if len(v) > 1]

    return {
        "total_parsed_sections": len(parsed.sections),
        "skipped_invalid_units": parsed.skipped,
        "non_class_sections": non_class,
        "zero_registered": zero_reg,
        "no_sessions": no_sessions,
        "no_teacher": no_teacher,
        "schedulable_gt45": gt45,
        "schedulable_gt50": gt50,
        "talfigh_cluster_count": len(multi_clusters),
        "merged_member_count": sum(len(c) - 1 for c in multi_clusters),
        "true_teacher_conflicts": true_conflicts,
        "baseline_sessions": total_sessions_in_file,
        "baseline_teacher_gap_hours": teacher_gap_hours,
        "baseline_teacher_presence_days": sum(len(d) for d in teacher_days.values()),
        "baseline_noon_sessions": noon_count,
        "find": find,
    }


async def _run_experiment(
    xlsx_path: str,
    *,
    merge_talfigh: bool,
    split_cap: int | None,
    extra_days: int,
    per_level: float,
    total_seconds: float,
    label: str,
) -> dict:
    parsed = parse_workbook(xlsx_path)
    base = _analyze_university_baseline(parsed)
    find = base["find"]

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        await seed_room_kinds(conn)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with factory() as session:
        res = await import_workbook(session, parsed, project_name=f"4051-{label}", term_code="1405-1")
        pid = res.project_id

        # 1) تنظیمات اساتید از روی حضور فعلی + تعداد روزهای کمکی (extra_days)
        teachers = {t.id: t for t in (await session.execute(select(Teacher))).scalars().all()}
        sections = (await session.execute(select(Section).where(Section.project_id == pid))).scalars().all()
        courses = {c.id: c for c in (await session.execute(select(Course))).scalars().all()}

        sec_by_key: dict[str, list[Section]] = defaultdict(list)
        parsed_by_key = {f"{s.course_code}_{s.section_code}": s for s in parsed.sections}

        teacher_observed_days: dict[int, set[int]] = defaultdict(set)
        talfigh_groups: dict[str, list[Section]] = defaultdict(list)

        inactive_sections = 0
        for sec in sections:
            c = courses[sec.course_id]
            k = f"{c.code}_{sec.code}"
            psec = parsed_by_key.get(k)
            # بخش‌های فاقد جلسه، بی‌ثبت‌نام یا بی‌استاد در آزمایش قابل زمان‌بندی از ابتدا جداسازی می‌شوند
            if (
                not sec.is_schedulable
                or not psec
                or not psec.sessions
                or psec.registered == 0
                or sec.teacher_id is None
            ):
                sec.is_schedulable = False
                session.add(sec)
                inactive_sections += 1
                continue
            # تعداد جلسات واقعی از فایل (مثلاً اگر درس ۳ واحدی عملی+تئوری هر دو را هفتگی دارد)
            unit_eq = sum(2 if ss.parity == "both" else 1 for ss in psec.sessions)
            sec.meetings_override = max(1, min(6, unit_eq))
            session.add(sec)
            if sec.teacher_id:
                for ss in psec.sessions:
                    teacher_observed_days[sec.teacher_id].add(ss.day)
            root = find(k) if merge_talfigh else k
            talfigh_groups[root].append(sec)

        merged_out = 0
        if merge_talfigh:
            for root, group in talfigh_groups.items():
                if len(group) <= 1:
                    continue
                group.sort(key=lambda s: s.id)
                primary = group[0]
                primary.population = sum(s.population for s in group)
                session.add(primary)
                for dup in group[1:]:
                    dup.is_schedulable = False
                    session.add(dup)
                    merged_out += 1

        await session.flush()

        # 2) اعمال سیاست سقف جمعیت (مثلاً ۵۰ نفر) روی بخش‌های باقیمانده
        split_added = 0
        if split_cap is not None and split_cap > 0:
            sched_sections = (
                await session.execute(
                    select(Section).where(Section.project_id == pid, Section.is_schedulable.is_(True))
                )
            ).scalars().all()
            for sec in sched_sections:
                if sec.population <= split_cap:
                    continue
                sizes = balanced_group_sizes(sec.population, split_cap)
                sec.population = sizes[0]
                session.add(sec)
                for idx, part_pop in enumerate(sizes[1:], start=2):
                    session.add(
                        Section(
                            project_id=pid,
                            course_id=sec.course_id,
                            teacher_id=sec.teacher_id,
                            code=f"{sec.code}G{idx}",
                            population=part_pop,
                            meetings_override=sec.meetings_override,
                            required_room_type=sec.required_room_type,
                            week_parity=sec.week_parity,
                            is_schedulable=True,
                            notes=f"تقسیم متناسب {sec.code} ({idx}/{len(sizes)})",
                        )
                    )
                    split_added += 1

        # 3) دسترسی اساتید: روزهای حضور واقعی در ۴۰۵۱ + extra_days (کل ۶ بازهٔ روزانه)
        for tid, t in teachers.items():
            obs = sorted(teacher_observed_days.get(tid, set()))
            if not obs:
                continue
            days = set(obs)
            candidate_days = [d for d in range(6) if d not in days]
            for d in candidate_days[:extra_days]:
                days.add(d)
            for d in sorted(days):
                session.add(
                    TeacherAvailability(
                        teacher_id=tid, project_id=pid, day_of_week=d, start_ordinal=0, end_ordinal=5
                    )
                )
        await session.commit()

        # اطمینان از ظرفیت حداقل برای نوع فضاها (در صورت ادغام تلفیقی یا وجود کلاس عادی)
        instance = await build_instance(session, pid)
        problems = validate(instance)
        blockers = [p for p in problems if p.severity == BLOCKING]

        result = solve_lexicographic(
            instance,
            SolveConfig(seconds_per_level=per_level, total_seconds=total_seconds, random_seed=42),
        )
        room_match = match_rooms(instance, result.placements, minimize_room_waste=True)
        metrics = compute_metrics(instance, result.placements, room_match.assignments)
        per_slot = Counter(result.placements.values())

    await engine.dispose()
    return {
        "label": label,
        "sections_inactive_or_nonclass": inactive_sections,
        "merged_talfigh_sections": merged_out,
        "split_added_sections": split_added,
        "total_meetings": len(instance.meetings),
        "rooms_available": len(instance.rooms),
        "blocking_count": sum(p.count for p in blockers),
        "blockers": [(p.code, p.count, p.message) for p in blockers],
        "assigned": result.assigned_count,
        "unassigned": len(result.unassigned),
        "elapsed": round(result.elapsed_seconds, 1),
        "room_match_status": room_match.status,
        "max_concurrent_rooms": max(per_slot.values()) if per_slot else 0,
        "goals": [(a.name, a.value, a.status) for a in result.achievements],
        "metrics": metrics.as_dict(),
    }


async def run_all(xlsx_path: str, per_level: float, total_seconds: float) -> None:
    parsed = parse_workbook(xlsx_path)
    base = _analyze_university_baseline(parsed)
    print("=== تحلیل داده‌های خام و برنامهٔ فعلی دانشگاه در ۴۰۵۱ ===")
    for k in (
        "total_parsed_sections",
        "skipped_invalid_units",
        "non_class_sections",
        "zero_registered",
        "no_sessions",
        "no_teacher",
        "schedulable_gt45",
        "schedulable_gt50",
        "talfigh_cluster_count",
        "merged_member_count",
        "baseline_sessions",
        "baseline_teacher_gap_hours",
        "baseline_teacher_presence_days",
        "baseline_noon_sessions",
    ):
        print(f"  {k}: {base[k]}")
    print(f"  true_teacher_conflicts: {len(base['true_teacher_conflicts'])} -> {base['true_teacher_conflicts']}")

    experiments = [
        ("A1: تلفیق‌ادغام‌شده + بدون سقف + روزهای حضور فعلی استاد", True, None, 0),
        ("B1: تلفیق‌ادغام‌شده + سقف ۴۵ نفر + روزهای حضور فعلی استاد", True, 45, 0),
        ("B2: تلفیق‌ادغام‌شده + سقف ۴۵ نفر + با ۱ روز انعطاف اضافی استاد", True, 45, 1),
    ]
    for title, merge_t, cap, extra_d in experiments:
        print(f"\n=== آزمایش {title} ===")
        out = await _run_experiment(
            xlsx_path,
            merge_talfigh=merge_t,
            split_cap=cap,
            extra_days=extra_d,
            per_level=per_level,
            total_seconds=total_seconds,
            label=title[:10],
        )
        print(
            f"  meetings={out['total_meetings']}, assigned={out['assigned']}, "
            f"unassigned={out['unassigned']}, merged_talfigh={out['merged_talfigh_sections']}, "
            f"split_added={out['split_added_sections']}, blockers={out['blocking_count']}"
        )
        if out["blockers"]:
            print("  blockers:", out["blockers"])
        print(
            f"  elapsed={out['elapsed']}s, peak_concurrent_rooms={out['max_concurrent_rooms']}/{out['rooms_available']}, "
            f"room_match={out['room_match_status']}"
        )
        m = out["metrics"]
        print(
            f"  metrics: gap={m['teacher_gap_hours']}h, noon={m['sessions_by_ordinal'].get(2, 0)}, "
            f"teacher_days={m['teacher_presence_days']}, room_fill={m['room_fill_pct']}%, waste={m['room_waste_seats']}"
        )
        print("  goals:", out["goals"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default=DEFAULT_XLSX)
    parser.add_argument("--per-level", type=float, default=15.0)
    parser.add_argument("--total", type=float, default=90.0)
    args = parser.parse_args()
    asyncio.run(run_all(args.path, args.per_level, args.total))
