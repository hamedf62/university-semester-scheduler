import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { api, type Course } from "../lib/api";
import { fa, fold } from "../lib/format";
import { canManageAvailability, useMe } from "../lib/roles";
import { ProjectPicker } from "../components/ProjectPicker";
import { WeeklyPlanner } from "../components/WeeklyPlanner";
import { TeacherAvailabilityPanel } from "../components/TeacherAvailabilityPanel";
import { CourseInfo, degreeBadgeClass } from "../components/CourseInfo";

/**
 * ثبت/اصلاح برنامهٔ حضور هفتگی.
 * - استاد: فقط برای یک ترم فعال پیش‌رو زمان حضور و دروس پیشنهادی خود را ثبت می‌کند.
 * - مدیر گروه / کارشناس گروه / مدیر آموزش / مدیر سامانه: زمان‌بندی اساتید را تعریف و ویرایش می‌کنند.
 */
export function MyAvailabilityPage() {
  const qc = useQueryClient();
  const me = useMe();
  const isStaff = canManageAvailability(me);
  const onlySelf = !isStaff;

  const [projectId, setProjectId] = useState<number | null>(null);
  const [teacherId, setTeacherId] = useState<number | null>(null);
  const [teacherSearch, setTeacherSearch] = useState("");
  const [courseSearch, setCourseSearch] = useState("");

  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const activeProject = useMemo(
    () => projects.data?.find((p) => p.is_active) ?? projects.data?.[0] ?? null,
    [projects.data]
  );

  // استاد فقط به ترم فعال پیش‌رو دسترسی دارد
  useEffect(() => {
    if (onlySelf && activeProject) {
      setProjectId(activeProject.id);
    }
  }, [onlySelf, activeProject]);

  const effectiveProjectId = onlySelf ? (activeProject?.id ?? null) : projectId;

  const teachers = useQuery({ queryKey: ["manageable-teachers"], queryFn: api.manageableTeachers });

  const filteredTeachers = useMemo(() => {
    const list = teachers.data ?? [];
    const q = fold(teacherSearch);
    if (!q) return list;
    return list.filter((t) => fold(`${t.name} ${t.department}`).includes(q));
  }, [teachers.data, teacherSearch]);

  useEffect(() => {
    if (teacherId === null && teachers.data?.length) {
      setTeacherId((teachers.data.find((t) => t.is_self) ?? teachers.data[0]).id);
    }
  }, [teachers.data, teacherId]);

  const courses = useQuery({
    queryKey: ["courses"],
    queryFn: () => api.listAll<Course>("courses"),
    enabled: onlySelf
  });

  const myCourseIds = useQuery({
    queryKey: ["teacher-courses", teacherId, effectiveProjectId],
    queryFn: () => api.teacherCourses(teacherId!, effectiveProjectId!),
    enabled: onlySelf && teacherId !== null && effectiveProjectId !== null
  });

  const courseById = useMemo(() => {
    const map = new Map<number, Course>();
    for (const c of courses.data?.items ?? []) map.set(c.id, c);
    return map;
  }, [courses.data]);

  const selectedCourseSet = useMemo(() => new Set(myCourseIds.data ?? []), [myCourseIds.data]);

  const matchingCourses = useMemo(() => {
    const all = (courses.data?.items ?? []).filter((c) => c.is_active !== false);
    const q = fold(courseSearch);
    if (!q) return all.slice(0, 30);
    const out: Course[] = [];
    for (const c of all) {
      if (fold(`${c.name} ${c.code} ${c.department ?? ""} ${c.degree_level ?? ""}`).includes(q)) {
        out.push(c);
        if (out.length >= 40) break;
      }
    }
    return out;
  }, [courses.data, courseSearch]);

  const toggleCourse = useMutation({
    mutationFn: async (courseId: number) => {
      if (teacherId === null || effectiveProjectId === null) return;
      const current = myCourseIds.data ?? [];
      const next = current.includes(courseId)
        ? current.filter((id) => id !== courseId)
        : [...current, courseId];
      await api.setTeacherCourses(teacherId, effectiveProjectId, next);
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["teacher-courses", teacherId, effectiveProjectId] });
      await qc.invalidateQueries({ queryKey: ["teachers-overview"] });
    }
  });

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold">
            {onlySelf ? `${me?.display_name}، خوش آمدید 👋` : "برنامهٔ حضور اساتید"}
          </h1>
          {onlySelf ? (
            <p className="text-sm text-base-content/60">
              بازه‌هایی از هفته را که در دانشگاه حضور دارید برای ترم پیش‌رو انتخاب کنید؛ تغییرات خودکار ذخیره می‌شود.
            </p>
          ) : (
            <p className="text-sm text-base-content/60">
              زمان‌بندی حضور اساتید را در ترم انتخابی مشاهده، تعریف یا ویرایش کنید.
            </p>
          )}
        </div>

        {onlySelf ? (
          activeProject && (
            <div className="badge badge-primary badge-lg gap-1.5 py-3 px-4">
              <span>ترم فعال پیش‌رو:</span>
              <span className="font-bold">{activeProject.name}</span>
            </div>
          )
        ) : (
          <ProjectPicker value={projectId} onChange={setProjectId} />
        )}

        {isStaff && (
          <div className="flex flex-wrap items-center gap-2">
            <label className="input input-bordered input-sm flex items-center gap-1.5 w-48">
              <Search className="w-3.5 h-3.5 opacity-60" />
              <input
                type="text"
                className="grow"
                placeholder="جستجوی نام استاد…"
                value={teacherSearch}
                onChange={(e) => setTeacherSearch(e.target.value)}
              />
            </label>
            <select
              aria-label="استاد"
              className="select select-bordered select-sm"
              value={teacherId ?? ""}
              onChange={(e) => setTeacherId(Number(e.target.value))}
            >
              {filteredTeachers.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}{t.department ? ` — ${t.department}` : ""}{t.is_self ? " (من)" : ""}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {onlySelf && !projects.isLoading && !activeProject && (
        <div className="alert alert-warning">
          در حال حاضر ترم فعالی توسط مدیر سامانه تعریف و فعال نشده است.
        </div>
      )}

      {teachers.data && teachers.data.length === 0 && (
        <div className="alert">
          استادی برای ویرایش در دسترس شما نیست. حساب شما باید به یک استاد متصل شود.
        </div>
      )}

      {onlySelf && effectiveProjectId !== null && teacherId !== null && (
        <>
          <WeeklyPlanner projectId={effectiveProjectId} teacherId={teacherId} />

          <div className="card bg-base-100 shadow">
            <div className="card-body p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="card-title text-base">
                  دروس پیشنهادی من برای ترم پیش‌رو
                </h2>
                <span className="badge badge-primary badge-outline">
                  {fa(selectedCourseSet.size)} درس انتخاب‌شده
                </span>
              </div>

              <div className="alert alert-info alert-soft py-2 text-xs">
                <span>
                  انتخاب دروس توسط شما صرفاً به عنوان <strong>پیشنهاد و اولویت استاد</strong> ثبت می‌شود؛ مبنای برنامه‌ریزی و تصمیم نهایی تخصیص دروس به اساتید بر عهدهٔ <strong>گروه آموزشی</strong> است.
                </span>
              </div>

              {courses.isError && (
                <div className="alert alert-error py-2 text-sm">
                  <span>خطا در دریافت فهرست دروس: {(courses.error as Error).message}</span>
                </div>
              )}

              {toggleCourse.isError && (
                <div className="alert alert-error py-2 text-sm">
                  <span>{(toggleCourse.error as Error).message}</span>
                </div>
              )}

              {selectedCourseSet.size > 0 && (
                <div className="flex flex-wrap gap-2">
                  {[...selectedCourseSet].map((cid) => {
                    const course = courseById.get(cid);
                    return (
                      <div
                        key={cid}
                        className="flex items-center gap-2 rounded-xl border border-primary/40 bg-primary/10 px-3 py-1.5 text-sm"
                      >
                        <span className="font-bold text-base-content">
                          {course ? course.name : `#${fa(cid)}`}
                        </span>
                        {course && (
                          <>
                            <span className="badge badge-xs badge-outline font-medium tabular-nums">
                              {fa(course.code)}
                            </span>
                            <span className="badge badge-xs badge-primary font-semibold">
                              {fa(course.units)} واحد
                            </span>
                            {course.degree_level && (
                              <span className={`badge badge-xs font-semibold ${degreeBadgeClass(course.degree_level)}`}>
                                {course.degree_level}
                              </span>
                            )}
                          </>
                        )}
                        <button
                          type="button"
                          aria-label={`حذف ${course?.name ?? cid}`}
                          className="btn btn-ghost btn-xs btn-circle text-error"
                          disabled={toggleCourse.isPending}
                          onClick={() => toggleCourse.mutate(cid)}
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}

              <label className="input input-bordered flex items-center gap-2 max-w-lg">
                <Search className="w-4 h-4 opacity-60" />
                <input
                  type="text"
                  className="grow text-sm"
                  placeholder="بخشی از نام درس، شماره درس، گروه یا مقطع را بنویسید…"
                  value={courseSearch}
                  onChange={(e) => setCourseSearch(e.target.value)}
                />
                {courseSearch && (
                  <button
                    type="button"
                    className="btn btn-ghost btn-xs btn-circle"
                    onClick={() => setCourseSearch("")}
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </label>

              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3 max-h-[26rem] overflow-y-auto p-0.5">
                {courses.isLoading && (
                  <div className="col-span-full py-6 text-center">
                    <span className="loading loading-spinner loading-md text-primary" />
                  </div>
                )}
                {matchingCourses.map((course) => {
                  const picked = selectedCourseSet.has(course.id);
                  return (
                    <button
                      key={course.id}
                      type="button"
                      disabled={toggleCourse.isPending}
                      onClick={() => toggleCourse.mutate(course.id)}
                      className={`group flex items-start justify-between gap-3 rounded-xl border-2 p-3.5 text-right transition-all cursor-pointer ${
                        picked
                          ? "border-primary bg-primary/5 shadow-sm"
                          : "border-base-300 bg-base-100 hover:border-primary/50 hover:shadow-sm"
                      }`}
                    >
                      <CourseInfo course={course} />
                      <span
                        className={`btn btn-xs shrink-0 mt-0.5 pointer-events-none ${
                          picked ? "btn-primary" : "btn-outline btn-ghost border-base-300"
                        }`}
                      >
                        {picked ? "✓ انتخاب‌شده" : "+ پیشنهاد"}
                      </span>
                    </button>
                  );
                })}
                {!courses.isLoading && matchingCourses.length === 0 && (
                  <p className="col-span-full py-4 text-center text-sm text-base-content/60">
                    درسی با عبارت «{courseSearch}» پیدا نشد.
                  </p>
                )}
              </div>
            </div>
          </div>
        </>
      )}

      {isStaff && effectiveProjectId !== null && teacherId !== null && (
        <div className="card bg-base-100 shadow p-4">
          <TeacherAvailabilityPanel projectId={effectiveProjectId} teacherId={teacherId} />
        </div>
      )}
    </section>
  );
}
