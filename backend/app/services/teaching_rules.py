"""قواعد مشترک تخصیص استاد به درس.

یک گروه درس هرگز بدون استاد نیست. استاد باید فعال، برای آن درس «توانا»
(ردیف در TeacherCourse) و عضو اساتید همان ترم باشد؛ عضویت ترم در صورت
نبود به‌طور خودکار ثبت می‌شود تا واردکردن داده‌های قدیمی شکسته نشود.
"""

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import Course, Teacher, TeacherCourse
from app.models.auth import CohortCourse


async def ensure_capable_teacher(
    session: AsyncSession, *, project_id: int, course_id: int, teacher_id: int
) -> Teacher:
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(422, "استاد انتخاب‌شده در فهرست اساتید سامانه نیست.")
    if not teacher.is_active:
        raise HTTPException(422, f"«{teacher.name}» غیرفعال است و قابل انتخاب نیست.")
    capable = (
        await session.execute(
            select(TeacherCourse.teacher_id)
            .where(TeacherCourse.project_id == project_id)
            .where(TeacherCourse.teacher_id == teacher_id)
            .where(TeacherCourse.course_id == course_id)
            .limit(1)
        )
    ).first()
    if capable is None:
        course = await session.get(Course, course_id)
        title = course.name if course else f"#{course_id}"
        raise HTTPException(
            422,
            f"«{teacher.name}» برای درس «{title}» تعریف نشده است؛ "
            "ابتدا در صفحهٔ اساتید، دروس قابل تدریس ایشان را ثبت کنید.",
        )
    from app.api.teachers import ensure_project_teacher

    await ensure_project_teacher(session, project_id, teacher_id)
    return teacher


async def validate_cohort_teacher(
    session: AsyncSession, *, project_id: int, course_id: int, teacher_id: int | None
) -> int:
    if teacher_id is None:
        raise HTTPException(422, "برای هر درس باید استاد مشخص شود.")
    teacher = await ensure_capable_teacher(
        session, project_id=project_id, course_id=course_id, teacher_id=teacher_id
    )
    return teacher.id


def section_missing_teacher_ids(cohorts: list[CohortCourse]) -> list[int]:
    return [row.course_id for row in cohorts if row.teacher_id is None]