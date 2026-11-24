import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import SolverRun
from app.services.excel import build_workbook
from app.services.report import build_report
from app.utils.jalali import to_jalali

router = APIRouter(prefix="/exports", tags=["Exports"])


@router.get("/{run_id}.xlsx")
async def export_run(run_id: str, session: AsyncSession = Depends(get_session)):
    row = (
        (await session.execute(select(SolverRun).where(SolverRun.run_id == run_id)))
        .scalars()
        .first()
    )
    if row is None:
        raise HTTPException(404, "run not found")
    if row.status != "completed":
        raise HTTPException(409, f"run is {row.status}")
    report = await build_report(session, run_id)
    meta = {
        "goals": json.loads(row.goal_json or "[]"),
        "metrics": json.loads(row.metrics_json or "{}"),
    }
    payload = build_workbook(report, meta, generated_at=datetime.now())
    filename = f"timetable-{to_jalali(datetime.now()).replace('/', '-')}-{run_id[:8]}.xlsx"
    return StreamingResponse(
        content=iter([payload]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
