from fastapi import Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.crud import build_crud_router
from app.db import get_session
from app.models import Assignment, Classroom, ClassroomUnavailability, Course, ProjectRoomState, StudentGroup
from app.models.auth import Role
from app.schemas.catalog import ClassroomRead, ClassroomWrite
from app.schemas.teaching import CourseRead, CourseWrite, GroupRead, GroupWrite
from app.services.auth import require_role
from app.services.import_courses_excel import import_courses_xlsx

_CONTENT = (Role.SCHEDULER, Role.DEPARTMENT_HEAD, Role.DEPARTMENT_EXPERT)
_COURSE_ADMINS = (Role.SCHEDULER, Role.EDUCATION_ADMIN)

# تعریف و تغییر دروس فقط بر عهدهٔ مدیر سیستم و مدیر آموزش است؛
# کارشناس گروه و مدیر گروه فقط دروس را به ترم و اساتید اختصاص می‌دهند.
course_router = build_crud_router(
    model=Course,
    read_model=CourseRead,
    write_model=CourseWrite,
    prefix="/courses",
    tag="Courses",
    kind_field="required_room_type",
    search_fields=("name", "code", "department", "degree_level"),
    write_roles=_COURSE_ADMINS,
)


@course_router.post(
    "/import-excel",
    dependencies=[Depends(require_role(*_COURSE_ADMINS))],
)
async def import_courses_from_excel(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
):
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(422, "لطفاً یک فایل اکسل با پسوند xlsx ارسال کنید.")
    content = await file.read()
    if not content:
        raise HTTPException(422, "فایل اکسل خالی است.")
    return await import_courses_xlsx(session, content)
room_router = build_crud_router(
    model=Classroom,
    read_model=ClassroomRead,
    write_model=ClassroomWrite,
    prefix="/classrooms",
    tag="Classrooms",
    kind_field="type",
    delete_references=(Assignment.room_id, ClassroomUnavailability.classroom_id, ProjectRoomState.classroom_id),
    search_fields=("name", "code"),
    write_roles=(Role.SCHEDULER, Role.EDUCATION_ADMIN),
)
# گروه‌های دانشجویی را کارشناسان گروه وارد می‌کنند.
group_router = build_crud_router(
    model=StudentGroup,
    read_model=GroupRead,
    write_model=GroupWrite,
    prefix="/groups",
    tag="Groups",
    search_fields=("name", "code"),
    write_roles=_CONTENT,
)