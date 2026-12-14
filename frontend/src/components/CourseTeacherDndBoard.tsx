import { useMemo, useState } from "react";
import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent
} from "@dnd-kit/core";
import { CSS } from "@dnd-kit/utilities";
import { BookOpen, GripVertical, Search, UserCheck, X } from "lucide-react";
import type { Course, TeacherOverview } from "../lib/api";
import { fa } from "../lib/format";

/** سقف کارت‌های هم‌زمان در هر ستون؛ با فهرست کامل گلستان (هزاران رکورد)
 *  رندر همهٔ کارت‌ها مرورگر را قفل می‌کرد. جست‌وجو همچنان روی کل فهرست است. */
const RENDER_CAP = 150;

interface Props {
  courses: Course[];
  teachers: TeacherOverview[];
  roomKindLabels?: Record<string, string>;
  onAssign: (teacherId: number, courseId: number) => Promise<void> | void;
  onUnassign: (teacherId: number, courseId: number) => Promise<void> | void;
  busy?: boolean;
}

export function CourseTeacherDndBoard({
  courses,
  teachers,
  roomKindLabels = {},
  onAssign,
  onUnassign,
  busy = false
}: Props) {
  const [courseSearch, setCourseSearch] = useState("");
  const [teacherSearch, setTeacherSearch] = useState("");
  const [activeCourseId, setActiveCourseId] = useState<number | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } })
  );

  const courseById = useMemo(() => {
    const map = new Map<number, Course>();
    for (const c of courses) map.set(c.id, c);
    return map;
  }, [courses]);

  const filteredCourses = useMemo(() => {
    const q = courseSearch.trim().toLowerCase();
    return courses.filter(
      (c) =>
        !q ||
        c.name.toLowerCase().includes(q) ||
        c.code.toLowerCase().includes(q)
    );
  }, [courses, courseSearch]);

  const filteredTeachers = useMemo(() => {
    const q = teacherSearch.trim().toLowerCase();
    return teachers.filter(
      (t) =>
        t.is_active &&
        (!q ||
          t.name.toLowerCase().includes(q) ||
          (t.department ?? "").toLowerCase().includes(q) ||
          (t.code ?? "").toLowerCase().includes(q))
    );
  }, [teachers, teacherSearch]);

  /* شمارش «هر درس چند استاد دارد» یک‌بار محاسبه می‌شود، نه برای هر کارت درس.
   * با ۱٬۹۲۴ درس و ۳٬۳۵۶ استاد محاسبهٔ درون‌رندر ده‌ها میلیون مقایسه می‌شد. */
  const assignedByCourse = useMemo(() => {
    const counts = new Map<number, number>();
    for (const teacher of teachers) {
      for (const courseId of teacher.course_ids) {
        counts.set(courseId, (counts.get(courseId) ?? 0) + 1);
      }
    }
    return counts;
  }, [teachers]);

  /* هر ستون فقط بخشی از فهرست را رندر می‌کند؛ اسکرول بی‌پایان نیست و با
   * دادهٔ واقعی گلستان هزاران کارت هم‌زمان ساخته می‌شد. */
  const visibleCourses = useMemo(() => filteredCourses.slice(0, RENDER_CAP), [filteredCourses]);
  const visibleTeachers = useMemo(() => filteredTeachers.slice(0, RENDER_CAP), [filteredTeachers]);

  const activeCourse = activeCourseId ? courseById.get(activeCourseId) ?? null : null;

  const handleDragStart = (event: DragStartEvent) => {
    const cid = event.active.data.current?.courseId as number | undefined;
    setActiveCourseId(cid ?? null);
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    setActiveCourseId(null);
    const cid = event.active.data.current?.courseId as number | undefined;
    const tid = event.over?.data.current?.teacherId as number | undefined;
    if (!cid || !tid || busy) return;
    await onAssign(tid, cid);
  };

  return (
    <DndContext sensors={sensors} onDragStart={handleDragStart} onDragEnd={handleDragEnd}>
      <div className="grid gap-4 lg:grid-cols-12 items-start">
        <div className="lg:col-span-5 card bg-base-100 shadow">
          <div className="card-body p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-bold">
                <BookOpen className="w-4 h-4 text-primary" />
                <span>دروس ({fa(filteredCourses.length)})</span>
              </div>
              <span className="text-xs text-base-content/60">بکشید و روی استاد رها کنید</span>
            </div>

            <label className="input input-bordered input-sm flex items-center gap-2">
              <Search className="w-3.5 h-3.5 opacity-60" />
              <input
                type="text"
                className="grow"
                placeholder="جستجوی درس یا کد…"
                value={courseSearch}
                onChange={(e) => setCourseSearch(e.target.value)}
              />
            </label>

            <div className="space-y-1.5 max-h-[540px] overflow-y-auto pr-1">
              {visibleCourses.map((course) => (
                <DraggableCourseCard
                  key={course.id}
                  course={course}
                  roomKindLabel={roomKindLabels[course.required_room_type] ?? course.required_room_type}
                  assignedCount={assignedByCourse.get(course.id) ?? 0}
                />
              ))}
              {filteredCourses.length === 0 && (
                <p className="text-center text-sm text-base-content/60 py-6">درسی یافت نشد.</p>
              )}
              {filteredCourses.length > visibleCourses.length && (
                <p className="text-center text-xs text-base-content/50 py-2">
                  {fa(visibleCourses.length)} درس از {fa(filteredCourses.length)} نمایش داده شد —
                  برای دیدن بقیه جست‌وجو کنید.
                </p>
              )}
            </div>
          </div>
        </div>

        <div className="lg:col-span-7 card bg-base-100 shadow">
          <div className="card-body p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-bold">
                <UserCheck className="w-4 h-4 text-success" />
                <span>اساتید ({fa(filteredTeachers.length)})</span>
              </div>
              <span className="text-xs text-base-content/60">محل رها کردن درس</span>
            </div>

            <label className="input input-bordered input-sm flex items-center gap-2">
              <Search className="w-3.5 h-3.5 opacity-60" />
              <input
                type="text"
                className="grow"
                placeholder="جستجوی استاد یا گروه آموزشی…"
                value={teacherSearch}
                onChange={(e) => setTeacherSearch(e.target.value)}
              />
            </label>

            <div className="grid gap-2.5 sm:grid-cols-2 max-h-[540px] overflow-y-auto pr-1">
              {visibleTeachers.map((teacher) => (
                <DroppableTeacherCard
                  key={teacher.id}
                  teacher={teacher}
                  courseById={courseById}
                  onUnassign={(courseId) => onUnassign(teacher.id, courseId)}
                  busy={busy}
                />
              ))}
              {filteredTeachers.length === 0 && (
                <p className="col-span-full text-center text-sm text-base-content/60 py-6">استادی یافت نشد.</p>
              )}
              {filteredTeachers.length > visibleTeachers.length && (
                <p className="col-span-full text-center text-xs text-base-content/50 py-2">
                  {fa(visibleTeachers.length)} استاد از {fa(filteredTeachers.length)} نمایش داده شد —
                  برای دیدن بقیه جست‌وجو کنید.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      <DragOverlay>
        {activeCourse ? (
          <div className="card bg-primary text-primary-content shadow-xl px-3 py-2 text-sm font-medium flex flex-row items-center gap-2">
            <GripVertical className="w-4 h-4" />
            <span>{activeCourse.name}</span>
            <span className="badge badge-sm badge-ghost">{fa(activeCourse.units)} واحد</span>
          </div>
        ) : null}
      </DragOverlay>
    </DndContext>
  );
}

function DraggableCourseCard({
  course,
  roomKindLabel,
  assignedCount
}: {
  course: Course;
  roomKindLabel: string;
  assignedCount: number;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: `course-${course.id}`,
    data: { courseId: course.id }
  });

  const style = transform ? { transform: CSS.Translate.toString(transform) } : undefined;

  return (
    <div
      ref={setNodeRef}
      style={style}
      {...listeners}
      {...attributes}
      className={`flex items-center justify-between gap-2 rounded-lg border border-base-300 bg-base-200/40 px-3 py-2 text-sm cursor-grab active:cursor-grabbing hover:border-primary/60 transition ${
        isDragging ? "opacity-40" : ""
      }`}
    >
      <div className="flex items-center gap-2 min-w-0">
        <GripVertical className="w-4 h-4 text-base-content/40 shrink-0" />
        <div className="min-w-0">
          <div className="font-medium truncate">{course.name}</div>
          <div className="text-xs text-base-content/60 flex items-center gap-1.5">
            <span className="font-mono">{course.code}</span>
            <span>·</span>
            <span>{fa(course.units)} واحد</span>
            <span>·</span>
            <span>{roomKindLabel}</span>
          </div>
        </div>
      </div>
      <span className={`badge badge-xs shrink-0 ${assignedCount > 0 ? "badge-success badge-outline" : "badge-warning"}`}>
        {assignedCount > 0 ? `${fa(assignedCount)} استاد` : "بدون استاد"}
      </span>
    </div>
  );
}

function DroppableTeacherCard({
  teacher,
  courseById,
  onUnassign,
  busy
}: {
  teacher: TeacherOverview;
  courseById: Map<number, Course>;
  onUnassign: (courseId: number) => void;
  busy: boolean;
}) {
  const { isOver, setNodeRef } = useDroppable({
    id: `teacher-${teacher.id}`,
    data: { teacherId: teacher.id }
  });

  return (
    <div
      ref={setNodeRef}
      className={`rounded-xl border p-3 space-y-2 transition ${
        isOver
          ? "border-primary bg-primary/10 ring-2 ring-primary/30"
          : "border-base-300 bg-base-200/30"
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="font-bold text-sm truncate">{teacher.name}</div>
          <div className="text-xs text-base-content/60 truncate">
            {teacher.department || "گروه ثبت‌نشده"} · سقف {fa(teacher.max_sessions_per_week)} جلسه
          </div>
        </div>
        <span className="badge badge-xs badge-ghost shrink-0">
          {fa(teacher.course_ids.length)} درس
        </span>
      </div>

      <div className="flex flex-wrap gap-1 min-h-[28px]">
        {teacher.course_ids.map((cid) => {
          const c = courseById.get(cid);
          return (
            <span key={cid} className="badge badge-sm badge-primary badge-outline gap-1 max-w-full">
              <span className="truncate max-w-[140px]">{c?.name ?? `#${cid}`}</span>
              <button
                type="button"
                aria-label={`حذف ${c?.name ?? cid}`}
                disabled={busy}
                className="hover:text-error cursor-pointer"
                onClick={() => onUnassign(cid)}
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          );
        })}
        {teacher.course_ids.length === 0 && (
          <span className="text-xs text-base-content/40 italic">درس را اینجا رها کنید…</span>
        )}
      </div>
    </div>
  );
}
