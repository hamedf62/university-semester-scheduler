from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db import get_session
from app.models import Project, SolverRun

router = APIRouter(prefix="/projects", tags=["Projects"])


class ProjectWrite(BaseModel):
    name: str
    term_id: int
    description: str = ""
    is_active: bool = True


@router.get("", response_model=List[Project])
async def list_projects(session: AsyncSession = Depends(get_session)):
    return list(
        (await session.execute(select(Project).order_by(Project.id.desc()))).scalars().all()
    )


@router.post("", response_model=Project, status_code=201)
async def create_project(payload: ProjectWrite, session: AsyncSession = Depends(get_session)):
    project = Project(**payload.model_dump())
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.get("/{project_id}", response_model=Project)
async def read_project(project_id: int, session: AsyncSession = Depends(get_session)):
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: int, session: AsyncSession = Depends(get_session)):
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    await session.delete(project)
    await session.commit()


@router.get("/{project_id}/precheck")
async def project_precheck(project_id: int, session: AsyncSession = Depends(get_session)):
    from app.services.instance_builder import build_instance
    from app.solver.validate import validate

    instance = await build_instance(session, project_id)
    problems = validate(instance)
    problems.sort(key=lambda p: (p.severity != "blocking", -p.count))
    return [
        {
            "severity": p.severity,
            "code": p.code,
            "message": p.message,
            "section_id": p.section_id,
            "count": p.count,
        }
        for p in problems
    ]


@router.get("/{project_id}/latest-run")
async def latest_run(project_id: int, session: AsyncSession = Depends(get_session)):
    stmt = (
        select(SolverRun)
        .where(SolverRun.project_id == project_id, SolverRun.status == "completed")
        .order_by(SolverRun.id.desc())
        .limit(1)
    )
    run: Optional[SolverRun] = (await session.execute(stmt)).scalars().first()
    if run is None:
        return None
    import json

    return {
        "run_id": run.run_id,
        "finished_at": run.finished_at,
        "metrics": json.loads(run.metrics_json or "{}"),
    }
