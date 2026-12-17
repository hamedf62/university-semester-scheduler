import asyncio
import json
import uuid
from dataclasses import asdict, replace
from datetime import datetime, timezone


from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlmodel import delete, desc, select

from app.db import engine, get_session
from app.models import Assignment, Project, SolverRun, UnassignedSession
from app.models.auth import Role
from app.schemas.policy import GoalOrder, PlanningPolicy
from app.services.auth import require_role
from app.services.instance_builder import build_instance
from app.solver.goals import goal_value
from app.solver.metrics import compute_metrics, normalise_goal_values
from app.solver.rooms import match_rooms
from app.solver.solve import SolveConfig, solve_lexicographic
from app.services.progress import term_progress
from app.solver.validate import BLOCKING, validate

router = APIRouter(prefix="/runs", tags=["Runs"])
_progress: dict[str, dict] = {}


def _final_goal_value(instance, achievement, placements):
    """مقدار هدف را روی برنامهٔ نهایی حساب می‌کند، نه لحظهٔ حل آن سطح."""
    try:
        value = goal_value(instance, achievement.name, placements)
    except Exception:
        return achievement.value
    if value is None:
        return achievement.value
    return value if isinstance(value, float) else int(value)


class RunRequest(BaseModel):
    project_id: int
    seconds_per_level: float = 30.0
    total_seconds: float = 240.0
    workers: int = 0
    random_seed: int = 42
    # Accepted for legacy clients; never skips readiness or hard checks.
    force: bool = False
    enabled_goals: GoalOrder | None = None

    def to_config(self, policy: PlanningPolicy) -> SolveConfig:
        return SolveConfig(
            seconds_per_level=self.seconds_per_level,
            total_seconds=self.total_seconds,
            workers=self.workers,
            random_seed=self.random_seed,
            enabled_goals=list(policy.enabled_goals),
        )


async def _preflight(session, project_id, policy):
    readiness = await term_progress(session, project_id)
    instance = replace(await build_instance(session, project_id),
                       max_sessions_per_day_per_section=policy.max_sessions_per_day_per_section)
    problems = [asdict(p) for p in validate(instance) if p.severity == BLOCKING]
    blockers = list(dict.fromkeys([*readiness['blockers'], *(p['message'] for p in problems)]))
    detail = None
    if not readiness['ready'] or problems:
        detail = {'message': 'داده‌های این ترم کامل نیست و برنامه‌ریزی قابل اعتماد نیست: ' + ' '.join(blockers),
                  'blockers': blockers, 'problems': problems, 'percent': readiness['percent']}
    return instance, detail


@router.post("", status_code=202, dependencies=[Depends(require_role(Role.SCHEDULER))])
async def start_run(
    payload: RunRequest,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    project = await session.get(Project, payload.project_id)
    if project is None:
        raise HTTPException(404, 'project not found')
    if not project.is_active:
        raise HTTPException(
            403,
            "این پروژه آرشیو شده و غیرقابل تغییر است؛ اجرای برنامه‌ریزی فقط روی پروژهٔ فعال مجاز است.",
        )
    active_run = (
        (
            await session.execute(
                select(SolverRun)
                .where(
                    SolverRun.project_id == payload.project_id,
                    SolverRun.status.in_(["queued", "running"]),
                )
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if active_run is not None:
        raise HTTPException(
            409,
            "یک اجرای برنامه‌ریزی برای این پروژه هم‌اکنون در حال اجرا است؛ لطفاً تا پایان آن صبر کنید.",
        )
    policy = PlanningPolicy.model_validate_json(project.policy_json)
    if payload.enabled_goals is not None:
        policy = policy.model_copy(update={'enabled_goals': payload.enabled_goals})
    _, detail = await _preflight(session, project.id, policy)
    if detail:
        raise HTTPException(409, detail)
    run_id = str(uuid.uuid4())
    row = SolverRun(
        project_id=payload.project_id,
        run_id=run_id,
        status="queued",
        config_json=json.dumps({**payload.model_dump(exclude={'enabled_goals', 'force'}), 'policy': policy.model_dump()}),
    )
    session.add(row)
    await session.commit()
    _progress[run_id] = {"status": "queued", "progress": 0.0, "stage": "queued"}
    background.add_task(_execute_run, run_id)
    return {"run_id": run_id, "enabled_goals": list(policy.enabled_goals)}


@router.get("/{run_id}/status")
async def run_status(run_id: str, session: AsyncSession = Depends(get_session)):
    if run_id in _progress:
        return _progress[run_id]
    row = (
        (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
        .scalars()
        .first()
    )
    if row is None:
        raise HTTPException(404, "run not found")
    return {
        "status": row.status,
        "progress": row.progress,
        "stage": row.stage,
        "error": row.message,
        "level": row.stage,
    }


@router.get("/{run_id}/goals")
async def run_goals(run_id: str, session: AsyncSession = Depends(get_session)):
    from app.models import Program, StudentGroup

    row = (
        (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
        .scalars()
        .first()
    )
    if row is None:
        raise HTTPException(404, "run not found")
    goals = json.loads(row.goal_json or "[]")
    metrics = json.loads(row.metrics_json or "{}")
    per_group = metrics.get("per_group") or {}
    group_breakdown = []
    if per_group:
        raw_ids = [int(gid_str) for gid_str in per_group]
        real_ids = sorted({gid if gid >= 0 else (-gid) // 10000 for gid in raw_ids})
        groups = {
            g.id: g
            for g in (
                await session.execute(select(StudentGroup).where(StudentGroup.id.in_(real_ids)))
            )
            .scalars()
            .all()
        }
        program_ids = {g.program_id for g in groups.values() if g.program_id is not None}
        programs = (
            {
                p.id: p
                for p in (
                    await session.execute(select(Program).where(Program.id.in_(program_ids)))
                )
                .scalars()
                .all()
            }
            if program_ids
            else {}
        )
        for gid_str, stats in per_group.items():
            gid = int(gid_str)
            real_gid = gid if gid >= 0 else (-gid) // 10000
            slice_no = None if gid >= 0 else ((-gid) % 10000) + 1
            g = groups.get(real_gid)
            prog = programs.get(g.program_id) if g else None
            base_name = g.name if g else f"گروه {real_gid}"
            group_breakdown.append({
                "group_id": gid,
                "group_name": f"{base_name} — زیرگروه {slice_no}" if slice_no is not None else base_name,
                "program_name": prog.name if prog else "",
                "entry_year": g.entry_year if g else None,
                "entry_semester": g.entry_semester if g else None,
                "population": stats.get("population", g.population if g else 0),
                "presence_days": stats.get("presence_days", 0),
                "day_gaps": stats.get("day_gaps", 0),
                "gap_hours": stats.get("gap_hours", 0),
                "active_days": stats.get("active_days", []),
            })
        group_breakdown.sort(key=lambda x: (x["program_name"], x["entry_year"] or 0, x["entry_semester"] or 0, x["group_name"]))
    return {
        "goals": normalise_goal_values(goals, int(metrics.get("weeks") or 1)),
        "metrics": metrics,
        "group_breakdown": group_breakdown,
    }


@router.get("/{run_id}/assignments")
async def run_assignments(run_id: str, session: AsyncSession = Depends(get_session)):
    from app.services.report import build_report

    return await build_report(session, run_id)


async def _execute_run(run_id: str) -> None:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        row = (
            (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
            .scalars()
            .first()
        )
        if row is None:
            return

        def progress(info: dict) -> None:
            index = info.get("level_index") or 0
            total = info.get("levels_total") or 1
            _progress[run_id] = {
                **info,
                "status": "running",
                "progress": round(index / max(1, total), 3),
            }

        try:
            snapshot = json.loads(row.config_json)
            policy = PlanningPolicy.model_validate(snapshot['policy'])
            payload = RunRequest.model_validate(snapshot)
            instance, detail = await _preflight(session, row.project_id, policy)
            if detail:
                message = detail['message'][:2000]
                row.status, row.stage, row.message = "failed", "validation", message
                row.finished_at = datetime.now(timezone.utc)
                session.add(row)
                await session.commit()
                _progress.pop(run_id, None)
                return

            row.status, row.stage = "running", "solving"
            session.add(row)
            await session.commit()

            result = await asyncio.to_thread(
                solve_lexicographic, instance, payload.to_config(policy), progress
            )
            levels = len(policy.enabled_goals)
            progress({"stage": "rooms", "level": "assign_rooms", "level_index": levels, "levels_total": levels})
            room_match = await asyncio.to_thread(match_rooms, instance, result.placements, policy.minimize_room_waste)
            room_assignments = room_match.assignments
            metrics = compute_metrics(instance, result.placements, room_assignments)

            await session.execute(delete(Assignment).where(Assignment.run_id == run_id))
            await session.execute(
                delete(UnassignedSession).where(UnassignedSession.run_id == run_id)
            )

            room_by_key = {a.meeting_key: a.room_id for a in room_assignments}
            for key, slot_id in result.placements.items():
                section_id, meeting_index = key.split("#")
                room_id = room_by_key.get(key)
                if room_id is None:
                    session.add(
                        UnassignedSession(
                            run_id=run_id,
                            section_id=int(section_id),
                            meeting_index=int(meeting_index),
                            reason="کلاس مناسب با نوع/ظرفیت مورد نیاز یافت نشد",
                        )
                    )
                    continue
                session.add(
                    Assignment(
                        run_id=run_id,
                        section_id=int(section_id),
                        meeting_index=int(meeting_index),
                        timeslot_id=slot_id,
                        room_id=room_id,
                    )
                )
            for key in result.unassigned:
                section_id, meeting_index = key.split("#")
                session.add(
                    UnassignedSession(
                        run_id=run_id,
                        section_id=int(section_id),
                        meeting_index=int(meeting_index),
                        reason="تعارض منابع یا کمبود ظرفیت",
                    )
                )

            row.status = "completed"
            row.stage = "done"
            row.progress = 1.0
            row.finished_at = datetime.now(timezone.utc)
            row.goal_json = json.dumps(
                [
                    {
                        "name": a.name,
                        # مقدار نهاییِ همان برنامه بازمحاسبه می‌شود؛ سطح‌های بعدی
                        # می‌توانند یک هدف را بهتر کنند و عددِ لحظهٔ حل گمراه‌کننده است.
                        "value": _final_goal_value(instance, a, result.placements),
                        "status": a.status,
                    }
                    for a in result.achievements
                ],
                allow_nan=False,
                ensure_ascii=False,
            )
            row.metrics_json = json.dumps({**metrics.as_dict(), 'room_match_status': room_match.status}, ensure_ascii=False)
            session.add(row)
            await session.commit()
            _progress.pop(run_id, None)
        except Exception as exc:  # noqa: BLE001
            await session.rollback()
            fresh_row = (
                (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
                .scalars()
                .first()
            )
            if fresh_row is not None:
                fresh_row.status, fresh_row.stage, fresh_row.message = (
                    "failed",
                    "error",
                    str(exc)[:2000],
                )
                fresh_row.finished_at = datetime.now(timezone.utc)
                session.add(fresh_row)
                await session.commit()
            _progress.pop(run_id, None)


@router.get("/by-project/{project_id}")
async def list_runs(project_id: int, session: AsyncSession = Depends(get_session)):
    stmt = (
        select(SolverRun).where(SolverRun.project_id == project_id).order_by(desc(SolverRun.id))
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {
            "run_id": row.run_id,
            "status": row.status,
            "metrics": json.loads(row.metrics_json or "{}"),
            "started_at": row.started_at,
            "finished_at": row.finished_at,
        }
        for row in rows
    ]
