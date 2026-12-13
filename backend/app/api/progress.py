"""گزارش پیشرفت ورود داده و تخصیص‌های ترم.

مدیر آموزش درصد پیشرفت هر گروه آموزشی را می‌بیند و کارشناس فقط گروه خودش را؛
پیش از اجرای برنامه‌ریزی، همین گزارش دروازهٔ آمادگی است.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models.auth import Role, User
from app.services.auth import require_role
from app.services.progress import term_progress

router = APIRouter(prefix="/progress", tags=["Progress"])

_MANAGERS = (Role.SCHEDULER, Role.EDUCATION_ADMIN)
staff = require_role(
    Role.SCHEDULER, Role.EDUCATION_ADMIN, Role.DEPARTMENT_HEAD, Role.DEPARTMENT_EXPERT
)


@router.get("/{project_id}")
async def project_progress(
    project_id: int,
    department: str | None = None,
    user: User = Depends(staff),
    session: AsyncSession = Depends(get_session),
):
    """وضعیت ورود داده‌های ترم؛ کارشناس فقط گروه آموزشی خودش را می‌بیند."""
    if user.role in (Role.DEPARTMENT_EXPERT, Role.DEPARTMENT_HEAD):
        department = user.department or department
        if not department:
            raise HTTPException(
                403,
                "برای این کارشناس گروه آموزشی تعیین نشده است؛ با مدیر آموزش هماهنگ کنید.",
            )
    try:
        return await term_progress(session, project_id, department=department)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc