import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api, type Course, type Faculty, type GolestanJob, type GolestanSync, type TeacherInput,
  type TeacherOverview
} from "../lib/api";
import { CourseTeacherDndBoard } from "../components/CourseTeacherDndBoard";
import { fa } from "../lib/format";
import { canEditContent, canSyncGolestan, useMe } from "../lib/roles";

type Filter = "all" | "no-id" | "no-course" | "inactive";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "همه" },
  { key: "no-id", label: "بدون شناسه" },
  { key: "no-course", label: "بدون درس" },
  { key: "inactive", label: "غیرفعال" }
];

const EMPTY: TeacherInput = {
  first_name: "", last_name: "", code: "", national_code: "", department: "",
  faculty_id: null, max_sessions_per_week: 20, is_active: true
};

/** ارقام فارسی/عربی و نیم‌فاصله را برای جست‌وجو یکدست می‌کند. */
function fold(value: string): string {
  return value
    .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
    .replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/\u200c/g, " ")
    .toLowerCase();
}

export function TeachersPage() {
  const me = useMe();
  const editable = canEditContent(me);
  const queryClient = useQueryClient();

  const [filter, setFilter] = useState<Filter>("all");
  const [viewMode, setViewMode] = useState<"table" | "dnd">("table");
  const [needle, setNeedle] = useState("");
  const [editing, setEditing] = useState<TeacherOverview | null>(null);
  const [draft, setDraft] = useState<TeacherInput>(EMPTY);
  const [showForm, setShowForm] = useState(false);
  const [courseTarget, setCourseTarget] = useState<TeacherOverview | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [glResult, setGlResult] = useState<GolestanSync | null>(null);
  const formRef = useRef<HTMLDialogElement>(null);
  const courseRef = useRef<HTMLDialogElement>(null);
  const golestanRef = useRef<HTMLDialogElement>(null);

  const teachers = useQuery({ queryKey: ["teachers-overview"], queryFn: () => api.teacherOverview() });
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api.list<Course>("courses", { size: 500 }) });
  const faculties = useQuery({ queryKey: ["faculties"], queryFn: () => api.list<Faculty>("faculties", { size: 50 }) });
  const kinds = useQuery({ queryKey: ["room-kinds"], queryFn: api.roomKinds });

  const kindLabels = useMemo(
    () => Object.fromEntries((kinds.data ?? []).map((k) => [k.code, k.label])),
    [kinds.data]
  );

  const assignDnd = useMutation({
    mutationFn: async ({ teacherId, courseId, add }: { teacherId: number; courseId: number; add: boolean }) => {
      const target = (teachers.data ?? []).find((t) => t.id === teacherId);
      if (!target || !projectId) return;
      const next = add
        ? Array.from(new Set([...target.course_ids, courseId]))
        : target.course_ids.filter((id) => id !== courseId);
      await api.setTeacherCourses(teacherId, projectId, next);
    },
    onSuccess: async () => {
      await refresh();
      await queryClient.invalidateQueries({ queryKey: ["teacher-courses"] });
    },
    onError: (err: Error) => setNotice(err.message)
  });

  const courseName = useMemo(() => {
    const map = new Map<number, Course>();
    for (const course of courses.data?.items ?? []) map.set(course.id, course);
    return map;
  }, [courses.data]);

  const rows = useMemo(() => {
    const all = teachers.data ?? [];
    const pattern = fold(needle.trim());
    return all.filter((teacher) => {
      if (filter === "no-id" && teacher.code && teacher.national_code) return false;
      if (filter === "no-course" && teacher.course_ids.length > 0) return false;
      if (filter === "inactive" && teacher.is_active) return false;
      if (!pattern) return true;
      return fold(
        `${teacher.first_name} ${teacher.last_name} ${teacher.code ?? ""} ${teacher.national_code ?? ""}`
      ).includes(pattern);
    });
  }, [teachers.data, filter, needle]);

  const missingIdentity = (teachers.data ?? []).filter((t) => !t.code && !t.national_code).length;
  const withoutCourses = (teachers.data ?? []).filter((t) => t.course_ids.length === 0).length;

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["teachers-overview"] });
    await queryClient.invalidateQueries({ queryKey: ["teachers"] });
  };

  const openCreate = () => {
    setEditing(null);
    setDraft(EMPTY);
    setShowForm(true);
    formRef.current?.showModal();
  };

  const openEdit = (teacher: TeacherOverview) => {
    setEditing(teacher);
    setDraft({
      first_name: teacher.first_name, last_name: teacher.last_name,
      code: teacher.code ?? "", national_code: teacher.national_code ?? "",
      department: teacher.department ?? "",
      faculty_id: teacher.faculty_id, max_sessions_per_week: teacher.max_sessions_per_week,
      is_active: teacher.is_active
    });
    setShowForm(true);
    formRef.current?.showModal();
  };

  const save = useMutation({
    mutationFn: () => {
      const body: TeacherInput = {
        ...draft,
        code: draft.code?.trim() || null,
        national_code: draft.national_code?.trim() || null,
        department: draft.department?.trim() ?? "",
        faculty_id: draft.faculty_id ? Number(draft.faculty_id) : null,
        max_sessions_per_week: Number(draft.max_sessions_per_week || 20)
      };
      return editing ? api.updateTeacher(editing.id, body) : api.createTeacher(body);
    },
    onSuccess: async () => {
      formRef.current?.close();
      setNotice(editing ? "تغییرات ذخیره شد." : "استاد جدید ثبت شد.");
      await refresh();
    }
  });

  const remove = useMutation({
    mutationFn: (id: number) => api.deleteTeacher(id),
    onSuccess: async () => {
      setNotice("استاد حذف شد.");
      await refresh();
    },
    onError: (error: Error) => setNotice(error.message)
  });

  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const [courseProject, setCourseProject] = useState<number | null>(null);
  const projectId = courseProject ?? projects.data?.[0]?.id ?? 0;

  const courseIds = useQuery({
    queryKey: ["teacher-courses", courseTarget?.id, projectId],
    queryFn: () => api.teacherCourses(courseTarget!.id, projectId),
    enabled: courseTarget !== null && projectId > 0
  });
  const [picked, setPicked] = useState<number[] | null>(null);
  const [courseNeedle, setCourseNeedle] = useState("");

  const openCourses = (teacher: TeacherOverview) => {
    setCourseTarget(teacher);
    setPicked(null);
    setCourseNeedle("");
    courseRef.current?.showModal();
  };
  const chosen = picked ?? courseIds.data ?? [];

  const saveCourses = useMutation({
    mutationFn: () => api.setTeacherCourses(courseTarget!.id, projectId, chosen),
    onSuccess: async () => {
      courseRef.current?.close();
      setNotice("دروس استاد ذخیره شد.");
      await refresh();
      await queryClient.invalidateQueries({ queryKey: ["teacher-courses"] });
    }
  });

  const visibleCourses = useMemo(() => {
    const pattern = fold(courseNeedle.trim());
    const all = courses.data?.items ?? [];
    return pattern ? all.filter((c) => fold(`${c.name} ${c.code}`).includes(pattern)) : all;
  }, [courses.data, courseNeedle]);

  const [glJob, setGlJob] = useState<GolestanJob | null>(null);

  const golestanStatus = useQuery({
    queryKey: ["golestan-status"],
    queryFn: () => api.golestanStatus(),
    enabled: editable
  });

  // گزارش ۱۱۳۱ کامل چند دقیقه طول می‌کشد؛ کار در پس‌زمینه اجرا می‌شود و
  // پیشرفتش با همین کلید خوانده می‌شود تا مرورگر/پروکسی قطع نشود.
  const golestanJob = useQuery({
    queryKey: ["golestan-job"],
    queryFn: () => api.golestanJob(),
    enabled: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" ? 3000 : false;
    }
  });

  useEffect(() => {
    const job = golestanJob.data;
    if (!job) return;
    setGlJob(job);
    if (job.status === "done") {
      setGlResult({
        mode: job.mode,
        fetched: job.fetched,
        plan: job.plan,
        result: job.result,
        accounts: job.accounts,
        conflicts: job.conflicts,
        skipped: job.skipped
      });
      if (job.mode === "apply") {
        setNotice(
          `گلستان اعمال شد: ${fa(job.result?.created ?? 0)} استاد جدید و ` +
          `${fa(job.result?.updated ?? 0)} به‌روزرسانی.`
        );
        void refresh();
      }
    }
  }, [golestanJob.data]);

  const golestan = useMutation({
    mutationFn: (apply: boolean) => api.syncGolestan(apply),
    onSuccess: async (data) => {
      if ("status" in data) {
        setGlJob(data);
        await golestanJob.refetch();
      } else {
        setGlResult(data);
      }
    }
  });

  const openGolestan = () => {
    setGlResult(null);
    setGlJob(null);
    golestan.reset();
    golestanRef.current?.showModal();
  };

  const glRunning = golestan.isPending || glJob?.status === "queued" || glJob?.status === "running";

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">مدیریت اساتید</h1>
          <p className="text-sm text-base-content/60">
            اساتید برای کل سامانه ثبت می‌شوند، نه برای یک ترم. شمارهٔ استادی گلستان یا کد ملی،
            شناسهٔ یکتای هر استاد است و دروس قابل تدریس او پیش از برنامه‌ریزی تعیین می‌شود.
          </p>
        </div>
        {(editable || canSyncGolestan(me)) && (
          <div className="flex flex-wrap gap-2">
            {editable && (
              <div className="join">
                <button
                  type="button"
                  className={`btn btn-sm join-item ${viewMode === "table" ? "btn-active" : ""}`}
                  onClick={() => setViewMode("table")}
                >
                  فهرست اساتید
                </button>
                <button
                  type="button"
                  className={`btn btn-sm join-item ${viewMode === "dnd" ? "btn-active" : ""}`}
                  onClick={() => setViewMode("dnd")}
                >
                  تخصیص درس (Drag & Drop)
                </button>
              </div>
            )}
            {canSyncGolestan(me) && (
              <button className="btn btn-outline btn-sm" onClick={openGolestan}>
                دریافت از گلستان
              </button>
            )}
            {editable && (
              <button className="btn btn-primary btn-sm" onClick={openCreate}>
                + استاد جدید
              </button>
            )}
          </div>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="اساتید ثبت‌شده" value={fa(teachers.data?.length ?? 0)} />
        <Stat label="بدون شناسه (شمارهٔ استادی/کد ملی)" value={fa(missingIdentity)} tone="warning" />
        <Stat label="بدون درس تعریف‌شده" value={fa(withoutCourses)} tone="warning" />
      </div>

      {viewMode === "dnd" && editable && (
        <div className="space-y-3">
          {projects.data && projects.data.length > 0 && (
            <div className="flex items-center gap-2">
              <span className="text-sm font-medium">ترم / پروژه:</span>
              <select
                className="select select-bordered select-sm"
                value={projectId}
                onChange={(e) => setCourseProject(Number(e.target.value))}
              >
                {projects.data.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
          )}
          <CourseTeacherDndBoard
            courses={courses.data?.items ?? []}
            teachers={teachers.data ?? []}
            roomKindLabels={kindLabels}
            busy={assignDnd.isPending}
            onAssign={(teacherId, courseId) => assignDnd.mutateAsync({ teacherId, courseId, add: true })}
            onUnassign={(teacherId, courseId) => assignDnd.mutateAsync({ teacherId, courseId, add: false })}
          />
        </div>
      )}

      {viewMode === "table" && (<div className="card bg-base-100 shadow">
        <div className="card-body gap-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <input
              className="input input-bordered input-sm w-72"
              placeholder="جست‌وجوی نام، شمارهٔ استادی یا کد ملی…"
              value={needle}
              onChange={(event) => setNeedle(event.target.value)}
            />
            <div className="join">
              {FILTERS.map((item) => (
                <button
                  key={item.key}
                  className={`btn btn-sm join-item ${filter === item.key ? "btn-active" : ""}`}
                  onClick={() => setFilter(item.key)}
                >
                  {item.label}
                </button>
              ))}
            </div>
            <div className="flex-1" />
            <span className="text-xs text-base-content/60">
              {fa(rows.length)} از {fa(teachers.data?.length ?? 0)} استاد
            </span>
          </div>

          {notice && (
            <div className="alert alert-info alert-soft py-2 text-sm">
              <span>{notice}</span>
              <button className="btn btn-ghost btn-xs" onClick={() => setNotice(null)}>×</button>
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="table table-zebra table-sm">
              <thead>
                <tr>
                  <th>نام و نام خانوادگی</th>
                  <th>شمارهٔ استادی</th>
                  <th>کد ملی</th>
                  <th>دروس قابل تدریس</th>
                  <th>ترم‌ها</th>
                  <th>سقف هفتگی</th>
                  <th>وضعیت</th>
                  {editable && <th />}
                </tr>
              </thead>
              <tbody>
                {teachers.isLoading && (
                  <tr><td colSpan={8} className="py-8 text-center">در حال بارگذاری…</td></tr>
                )}
                {rows.map((teacher) => (
                  <tr key={teacher.id}>
                    <td>
                      <div className="font-medium">{teacher.first_name} {teacher.last_name}</div>
                      {teacher.department && (
                        <div className="text-xs text-base-content/50">{teacher.department}</div>
                      )}
                      {!teacher.code && !teacher.national_code && (
                        <span className="badge badge-warning badge-xs mt-1">شناسه ندارد</span>
                      )}
                      {teacher.temporary_code && (
                        <span className="badge badge-ghost badge-xs mt-1" title="شمارهٔ ساختگی واردات اولیه">
                          کد موقت
                        </span>
                      )}
                    </td>
                    <td className="font-mono text-xs">{teacher.code ? fa(teacher.code) : "—"}</td>
                    <td className="font-mono text-xs">{teacher.national_code ? fa(teacher.national_code) : "—"}</td>
                    <td className="max-w-[22rem]">
                      {teacher.course_ids.length === 0 ? (
                        <span className="text-xs text-warning">درسی تعریف نشده</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {teacher.course_ids.slice(0, 4).map((id) => (
                            <span key={id} className="badge badge-outline badge-sm">
                              {courseName.get(id)?.name ?? `#${id}`}
                            </span>
                          ))}
                          {teacher.course_ids.length > 4 && (
                            <span className="badge badge-ghost badge-sm">
                              +{fa(teacher.course_ids.length - 4)}
                            </span>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="text-xs">{fa(teacher.terms)}</td>
                    <td className="text-xs">{fa(teacher.max_sessions_per_week)}</td>
                    <td>
                      <span className={`badge badge-sm ${teacher.is_active ? "badge-success" : "badge-ghost"}`}>
                        {teacher.is_active ? "فعال" : "غیرفعال"}
                      </span>
                    </td>
                    {editable && (
                      <td className="text-left whitespace-nowrap">
                        <button className="btn btn-ghost btn-xs" onClick={() => openCourses(teacher)}>
                          دروس
                        </button>
                        <button className="btn btn-ghost btn-xs" onClick={() => openEdit(teacher)}>
                          ویرایش
                        </button>
                        <button
                          className="btn btn-ghost btn-xs text-error"
                          onClick={() => {
                            if (teacher.sections > 0) {
                              setNotice(
                                `«${teacher.first_name} ${teacher.last_name}» در ${fa(teacher.sections)} گروه درس به‌کار رفته است؛ ابتدا استاد آن گروه‌ها را تغییر دهید.`
                              );
                              return;
                            }
                            if (window.confirm(`استاد «${teacher.first_name} ${teacher.last_name}» حذف شود؟`)) {
                              remove.mutate(teacher.id);
                            }
                          }}
                        >
                          حذف
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
                {!teachers.isLoading && rows.length === 0 && (
                  <tr>
                    <td colSpan={8} className="py-8 text-center text-base-content/60">
                      استادی با این مشخصات پیدا نشد.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>)}

      <dialog ref={formRef} className="modal">
        <div className="modal-box max-w-2xl">
          <h3 className="mb-1 text-lg font-bold">
            {editing ? "ویرایش استاد" : "ثبت استاد جدید"}
          </h3>
          <p className="mb-4 text-xs text-base-content/60">
            نام و نام خانوادگی الزامی است. دست‌کم یکی از «شمارهٔ استادی گلستان» یا «کد ملی» باید
            پر شود و هیچ‌کدام نباید تکراری باشد.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="نام" required>
              <input className="input input-bordered input-sm w-full" value={draft.first_name}
                     onChange={(e) => setDraft({ ...draft, first_name: e.target.value })} />
            </Field>
            <Field label="نام خانوادگی" required>
              <input className="input input-bordered input-sm w-full" value={draft.last_name}
                     onChange={(e) => setDraft({ ...draft, last_name: e.target.value })} />
            </Field>
            <Field label="شمارهٔ استادی گلستان">
              <input className="input input-bordered input-sm w-full font-mono" dir="ltr"
                     placeholder="مثلاً 100234"
                     value={draft.code ?? ""}
                     onChange={(e) => setDraft({ ...draft, code: e.target.value })} />
            </Field>
            <Field label="کد ملی">
              <input className="input input-bordered input-sm w-full font-mono" dir="ltr"
                     placeholder="۱۰ رقم" maxLength={10}
                     value={draft.national_code ?? ""}
                     onChange={(e) => setDraft({ ...draft, national_code: e.target.value })} />
            </Field>
            <Field label="گروه آموزشی">
              <input className="input input-bordered input-sm w-full"
                     placeholder="مثلاً مهندسی کامپیوتر"
                     value={draft.department ?? ""}
                     onChange={(e) => setDraft({ ...draft, department: e.target.value })} />
            </Field>
            <Field label="دانشکده">
              <select className="select select-bordered select-sm w-full"
                      value={draft.faculty_id ?? ""}
                      onChange={(e) => setDraft({ ...draft, faculty_id: e.target.value ? Number(e.target.value) : null })}>
                <option value="">—</option>
                {(faculties.data?.items ?? []).map((faculty) => (
                  <option key={faculty.id} value={faculty.id}>{faculty.name}</option>
                ))}
              </select>
            </Field>
            <Field label="سقف جلسهٔ هفتگی">
              <input type="number" min={1} max={40} className="input input-bordered input-sm w-full"
                     value={draft.max_sessions_per_week ?? 20}
                     onChange={(e) => setDraft({ ...draft, max_sessions_per_week: Number(e.target.value) })} />
            </Field>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="checkbox checkbox-sm"
                     checked={draft.is_active ?? true}
                     onChange={(e) => setDraft({ ...draft, is_active: e.target.checked })} />
              استاد فعال است و می‌تواند در ترم انتخاب شود
            </label>
          </div>

          {save.isError && (
            <div className="alert alert-error alert-soft mt-4 py-2 text-sm">
              {(save.error as Error).message}
            </div>
          )}

          <div className="modal-action">
            <button className="btn btn-ghost btn-sm" onClick={() => formRef.current?.close()}>
              انصراف
            </button>
            <button className="btn btn-primary btn-sm" onClick={() => save.mutate()}
                    disabled={save.isPending || !showForm}>
              {save.isPending ? "در حال ذخیره…" : "ذخیره"}
            </button>
          </div>
        </div>
        <form method="dialog" className="modal-backdrop"><button>بستن</button></form>
      </dialog>

      <dialog ref={courseRef} className="modal">
        <div className="modal-box max-w-2xl">
          <h3 className="text-lg font-bold">
            دروس قابل تدریس — {courseTarget?.first_name} {courseTarget?.last_name}
          </h3>
          <p className="mb-3 text-xs text-base-content/60">
            یک استاد می‌تواند چند درس بدهد و یک درس می‌تواند استادان متعدد داشته باشد. این فهرست
            پیش از برنامه‌ریزی، مبنای انتخاب استاد برای گروه‌های درس است.
          </p>
          <div className="mb-2 flex items-center gap-2">
            <label className="text-sm text-base-content/70">ترم:</label>
            <select className="select select-bordered select-sm"
                    value={projectId}
                    onChange={(e) => { setCourseProject(Number(e.target.value)); setPicked(null); }}>
              {(projects.data ?? []).map((project) => (
                <option key={project.id} value={project.id}>{project.name}</option>
              ))}
            </select>
            <span className="text-xs text-base-content/50">
              این فهرست برای همین ترم ذخیره می‌شود.
            </span>
          </div>
          <input className="input input-bordered input-sm mb-2 w-full" placeholder="جست‌وجوی درس…"
                 value={courseNeedle} onChange={(e) => setCourseNeedle(e.target.value)} />
          <div className="max-h-80 overflow-y-auto rounded-box border border-base-300 p-2">
            {visibleCourses.map((course) => (
              <label key={course.id} className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 hover:bg-base-200">
                <input type="checkbox" className="checkbox checkbox-sm"
                       checked={chosen.includes(course.id)}
                       onChange={(e) =>
                         setPicked(
                           e.target.checked
                             ? [...chosen, course.id]
                             : chosen.filter((id) => id !== course.id)
                         )
                       } />
                <span className="text-sm">{course.name}</span>
                <span className="font-mono text-xs text-base-content/50">{course.code}</span>
                <span className="badge badge-ghost badge-xs mr-auto">{fa(course.units)} واحد</span>
              </label>
            ))}
            {visibleCourses.length === 0 && (
              <p className="p-4 text-center text-sm text-base-content/60">درسی پیدا نشد.</p>
            )}
          </div>
          {saveCourses.isError && (
            <div className="alert alert-error alert-soft mt-3 py-2 text-sm">
              {(saveCourses.error as Error).message}
            </div>
          )}
          <div className="modal-action">
            <span className="mr-auto text-xs text-base-content/60">{fa(chosen.length)} درس انتخاب شده</span>
            <button className="btn btn-ghost btn-sm" onClick={() => courseRef.current?.close()}>انصراف</button>
            <button className="btn btn-primary btn-sm" onClick={() => saveCourses.mutate()}
                    disabled={saveCourses.isPending}>
              ذخیره
            </button>
          </div>
        </div>
        <form method="dialog" className="modal-backdrop"><button>بستن</button></form>
      </dialog>

      <dialog ref={golestanRef} className="modal">
        <div className="modal-box max-w-2xl">
          <h3 className="text-lg font-bold">دریافت فهرست اساتید از گلستان</h3>
          <p className="mb-3 text-xs text-base-content/60">
            گزارش ۱۱۳۱ گلستان خوانده می‌شود. اول پیش‌نمایش بگیرید؛ هیچ استادی حذف نمی‌شود،
            سقف هفتگی و وضعیت فعال دست نمی‌خورد و شمارهٔ استادیِ متفاوت خودکار جایگزین نمی‌شود.
          </p>

          <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
            <span className={`badge badge-sm ${golestanStatus.data?.configured ? "badge-success" : "badge-warning"}`}>
              {golestanStatus.data?.configured ? "تنظیم‌شده" : "تنظیم نشده"}
            </span>
            <span className="font-mono text-base-content/60" dir="ltr">
              {golestanStatus.data?.url ?? "…"}
            </span>
            <span className="text-base-content/60">
              اساتید فعلی: {fa(golestanStatus.data?.teachers_in_database ?? 0)}
            </span>
          </div>

          {golestanStatus.data && !golestanStatus.data.configured && (
            <div className="alert alert-warning alert-soft py-2 text-sm">
              <span>{golestanStatus.data.hint || "اتصال گلستان تنظیم نشده است."}</span>
            </div>
          )}

          {golestan.isError && (
            <div className="alert alert-error alert-soft mt-2 py-2 text-sm">
              <span>{(golestan.error as Error).message}</span>
            </div>
          )}

          {glResult && glResult.plan && (
            <div className="mt-3 space-y-2">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <Stat label="دریافت‌شده" value={fa(glResult.fetched)} />
                <Stat label="استاد جدید" value={fa(glResult.plan.creates)} />
                <Stat label="تغییر" value={fa(glResult.plan.updates)} />
                <Stat label="بی‌تغییر" value={fa(glResult.plan.unchanged)} />
              </div>

              {glResult.result && (
                <p className="text-sm">
                  اعمال شد: {fa(glResult.result.created)} ثبت، {fa(glResult.result.updated)} به‌روزرسانی
                  {glResult.result.skipped > 0 && `، ${fa(glResult.result.skipped)} رد‌شده`}.
                  {glResult.accounts && ` ${fa(glResult.accounts.created)} حساب ورود جدید برای اساتید ساخته شد (نام کاربری و رمز اولیه: کد ملی).`}
                </p>
              )}

              {(glResult.conflicts.length > 0 || glResult.skipped.length > 0 || (glResult.accounts?.conflicts.length ?? 0) > 0) && (
                <div className="max-h-40 overflow-y-auto rounded-box border border-base-300 p-2 text-xs">
                  {glResult.conflicts.map((line) => (
                    <p key={line} className="text-warning">! {line}</p>
                  ))}
                  {glResult.accounts?.conflicts.map((line) => (
                    <p key={line} className="text-warning">! {line}</p>
                  ))}
                  {glResult.skipped.map((line) => (
                    <p key={line} className="text-base-content/60">- {line}</p>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="modal-action">
            <button className="btn btn-ghost btn-sm" onClick={() => golestanRef.current?.close()}>
              بستن
            </button>
            <button
              className="btn btn-outline btn-sm"
              onClick={() => golestan.mutate(false)}
              disabled={glRunning || !golestanStatus.data?.configured}
            >
              {glRunning && glResult === null ? "در حال دریافت…" : "پیش‌نمایش"}
            </button>
            <button
              className="btn btn-primary btn-sm"
              onClick={() => golestan.mutate(true)}
              disabled={
                glRunning || !golestanStatus.data?.configured ||
                glResult === null || glResult.mode === "apply" ||
                !glResult.plan || glResult.plan.creates + glResult.plan.updates === 0
              }
            >
              اعمال روی پایگاه‌داده
            </button>
          </div>
        </div>
        <form method="dialog" className="modal-backdrop"><button>بستن</button></form>
      </dialog>
    </section>
  );
}

function Stat({ label, value, tone = "default" }: { label: string; value: string; tone?: "default" | "warning" }) {
  return (
    <div className="stat rounded-box bg-base-100 p-4 shadow">
      <div className="stat-title text-xs">{label}</div>
      <div className={`stat-value text-2xl ${tone === "warning" ? "text-warning" : ""}`}>{value}</div>
    </div>
  );
}

function Field({ label, required, children }: { label: string; required?: boolean; children: ReactNode }) {
  return (
    <label className="form-control w-full">
      <span className="label-text mb-1 text-xs">
        {label} {required && <span className="text-error">*</span>}
      </span>
      {children}
    </label>
  );
}