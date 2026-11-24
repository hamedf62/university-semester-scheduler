from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    auth,
    catalog,
    cohorts,
    expert,
    exports,
    org,
    projects,
    runs,
    sections,
    teachers,
    timeslots,
)
from app.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(lifespan=lifespan, title="University Semester Scheduler API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    auth.router,
    org.faculty_router,
    org.program_router,
    org.term_router,
    catalog.course_router,
    catalog.room_router,
    catalog.group_router,
    teachers.router,
    sections.router,
    cohorts.router,
    expert.router,
    projects.router,
    runs.router,
    exports.router,
    timeslots.router,
):
    app.include_router(router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok"}
