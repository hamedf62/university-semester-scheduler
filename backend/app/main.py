import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api import (
    admin,
    auth,
    catalog,
    cohorts,
    expert,
    exports,
    org,
    progress,
    projects,
    room_kinds,
    runs,
    sections,
    teachers,
    term,
    timeslots,
)
from app.db import engine, init_db
from app.models.auth import Role
from app.services.auth import current_user, require_role
from app.services.migrations import ensure_schema


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    # استقرار با create_all بالا می‌آید؛ ستون‌های جدید جدول‌های موجود را
    # همین‌جا اضافه می‌کنیم تا نسخهٔ در حال اجرا بدون alembic هم به‌روز شود.
    await ensure_schema(engine)
    yield


app = FastAPI(lifespan=lifespan, title="University Semester Scheduler API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ورود به سامانه برای همهٔ مسیرها الزامی است (به‌جز ورود). نقش «استاد» فقط
# به فهرست اساتید/ترم‌ها/برنامهٔ خودش دسترسی دارد، نه به داده‌های برنامه‌ریزی.
_authenticated = [Depends(current_user)]
_not_teacher = [
    Depends(
        require_role(
            Role.SCHEDULER, Role.EDUCATION_ADMIN, Role.DEPARTMENT_HEAD, Role.DEPARTMENT_EXPERT
        )
    )
]

app.include_router(auth.router, prefix="/api")
for router in (
    org.faculty_router,
    org.program_router,
    org.term_router,
    teachers.router,
    projects.router,
    timeslots.router,
    admin.router,
):
    app.include_router(router, prefix="/api", dependencies=_authenticated)

for router in (
    catalog.course_router,
    catalog.room_router,
    room_kinds.router,
    catalog.group_router,
    term.router,
    progress.router,
    sections.router,
    cohorts.router,
    expert.router,
    runs.router,
    exports.router,
):
    app.include_router(router, prefix="/api", dependencies=_not_teacher)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# ارائهٔ فرانت‌اند از همان پروسه (مسیر /scheduler) تا استقرار تک‌پروسه‌ای بماند:
# Traefik فقط /scheduler را به همین پورت می‌فرستد و /scheduler/api را
# با replacePathRegex به /api برمی‌گرداند.
# ---------------------------------------------------------------------------

SPA_DIR = os.getenv("SPA_DIR", str(Path(__file__).resolve().parents[2] / "frontend" / "dist"))
SPA_PREFIX = "/scheduler"


@app.get(f"{SPA_PREFIX}/{{full_path:path}}", include_in_schema=False)
async def spa(full_path: str):
    root = Path(SPA_DIR)
    if not root.is_dir():
        raise HTTPException(status_code=404, detail="فرانت‌اند ساخته نشده است.")
    candidate = (root / full_path).resolve()
    if candidate.is_file() and root in candidate.parents:
        return FileResponse(candidate)
    return FileResponse(root / "index.html")
