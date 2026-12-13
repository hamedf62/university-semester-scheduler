from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Project(SQLModel, table=True):
    """سناریوی برنامه‌ریزی برای یک نیمسال."""

    __tablename__ = "project"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    term_id: int = Field(foreign_key="term.id", index=True)
    faculty_id: Optional[int] = Field(default=None, foreign_key="faculty.id", index=True)
    description: str = Field(default="")
    is_active: bool = Field(default=True)
    policy_json: str = Field(default='{}', exclude=True)
    created_at: datetime = Field(default_factory=utcnow)


class SolverRun(SQLModel, table=True):
    __tablename__ = "solver_run"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    run_id: str = Field(index=True, unique=True)
    status: str = Field(default="queued")
    stage: str = Field(default="")
    progress: float = Field(default=0.0, ge=0, le=1)
    message: str = Field(default="")
    config_json: str = Field(default="{}")
    goal_json: str = Field(default="[]")
    metrics_json: str = Field(default="{}")
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None


class Assignment(SQLModel, table=True):
    __tablename__ = "assignment"
    __table_args__ = (
        # یک جلسه در هر ران فقط یک بار تخصیص می‌یابد
        {"sqlite_autoincrement": False},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(index=True)
    section_id: int = Field(foreign_key="section.id", index=True)
    meeting_index: int = Field(default=0, ge=0)
    timeslot_id: int = Field(foreign_key="timeslot.id")
    room_id: int = Field(foreign_key="classroom.id")


class UnassignedSession(SQLModel, table=True):
    __tablename__ = "unassigned_session"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(index=True)
    section_id: int = Field(foreign_key="section.id", index=True)
    meeting_index: int = Field(default=0, ge=0)
    reason: str = Field(default="")
