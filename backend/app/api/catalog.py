from app.api.crud import build_crud_router
from app.models import Assignment, Classroom, ClassroomUnavailability, Course, ProjectRoomState, StudentGroup
from app.models.auth import Role
from app.schemas.catalog import ClassroomRead, ClassroomWrite
from app.schemas.teaching import CourseRead, CourseWrite, GroupRead, GroupWrite

_CONTENT = (Role.SCHEDULER, Role.DEPARTMENT_HEAD, Role.DEPARTMENT_EXPERT)

course_router = build_crud_router(
    model=Course,
    read_model=CourseRead,
    write_model=CourseWrite,
    prefix="/courses",
    tag="Courses",
    kind_field="required_room_type",
    search_fields=("name", "code"),
    write_roles=_CONTENT,
)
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