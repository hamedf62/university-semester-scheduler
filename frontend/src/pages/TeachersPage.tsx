import { useMemo, useRef, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api, type Course, type Faculty, type TeacherInput, type TeacherOverview
} from "../lib/api";
import { CourseTeacherDndBoard } from "../components/CourseTeacherDndBoard";
import { GolestanSyncDialog } from "../components/GolestanSyncDialog";
import { fa, fold } from "../lib/format";
import { canEditContent, canSyncGolestan, useMe } from "../lib/roles";

type Filter = "all" | "no-availability" | "no-id" | "no-course" | "inactive";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "همه" },
  { key: "no-availability", label: "بدون زمان‌بندی (پیامک)" },
  { key: "no-id", label: "بدون شناسه" },
  { key: "no-course", label: "بدون درس" },
  { key: "inactive", label: "غیرفعال" }
];

const EMPTY: TeacherInput = {
  first_name: "", last_name: "", code: "", national_code: "", department: "",
  faculty_id: null, rank: "", employment: "", email: "", mobile: "",
  max_sessions_per_week: 20, is_active: true
};

/** تعداد سطرهای نمایش‌داده‌شده در هر بار؛ فهرست گلستان هزاران استاد دارد و
 *  رندر همهٔ آن‌ها با هم مرورگر را قفل می‌کند. */
const PAGE = 200;

export function TeachersPage() {
  const me = useMe();
  const editable = canEditContent(me);
  const queryClient = useQueryClient();

  const [filter, setFilter] = useState<Filter>("all");
  const [viewMode, setViewMode] = useState<"table" | "dnd">("table");
  const [needle, setNeedle] = useState("");
  const [shown, setShown] = useState(PAGE);
  const [editing, setEditing] = useState<TeacherOverview | null>(null);
  const [draft, setDraft] = useState<TeacherInput>(EMPTY);
  const [showForm, setShowForm] = useState(false);
  const [courseTarget, setCourseTarget] = useState<TeacherOverview | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<TeacherOverview | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showGolestan, setShowGolestan] = useState(false);
  const formRef = useRef<HTMLDialogElement>(null);
  const courseRef = useRef<HTMLDialogElement>(null);

  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const [courseProject, setCourseProject] = useState<number>(0);
  const projectId = courseProject || projects.data?.[0]?.id || 0;
  const overviewProjectId = viewMode === "dnd" && projectId ? projectId : undefined;

  const teachers = useQuery({
    queryKey: ["teachers-overview", overviewProjectId ?? "all"],
    queryFn: () =>
      overviewProjectId !== undefined
        ? api.teacherOverview({ project_id: overviewProjectId })
        : api.teacherOverview()
  });
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api.listAll<Course>("courses") });
  const faculties = useQuery({ queryKey: ["faculties"], queryFn: () => api.list<Faculty>("faculties", { size: 50 }) });
  const kinds = useQuery({ queryKey: ["room-kinds"], queryFn: api.roomKinds });

  const kindLabels = useMemo(
    () => Object.fromEntries((kinds.data ?? []).map((k) => [k.code, k.label])),
    [kinds.data]
  );

  const assignDnd = useMutation({
    mutationFn: async ({ teacherId, courseId, add }: { teacherId: number; courseId: number; add: boolean }) => {
      if (!projectId) return;
      const target = (teachers.data ?? []).find((t) => t.id === teacherId);
      if (!target) return;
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
      if (filter === "no-availability" && (!teacher.is_active || (teacher.availability_windows ?? 0) > 0)) return false;
      if (filter === "no-id" && teacher.code && teacher.national_code) return false;
      if (filter === "no-course" && teacher.course_ids.length > 0) return false;
      if (filter === "inactive" && teacher.is_active) return false;
      if (!pattern) return true;
      return fold(
        `${teacher.first_name} ${teacher.last_name} ${teacher.code ?? ""} ${teacher.national_code ?? ""} ${teacher.mobile ?? ""} ${teacher.department ?? ""}`
      ).includes(pattern);
    });
  }, [teachers.data, filter, needle]);

  const { missingIdentity, withoutCourses, withoutAvailability } = useMemo(() => {
    let missing = 0;
    let noCourses = 0;
    let noAvail = 0;
    for (const t of teachers.data ?? []) {
      if (!t.code && !t.national_code) missing += 1;
      if (t.course_ids.length === 0) noCourses += 1;
      if (t.is_active && (t.availability_windows ?? 0) === 0) noAvail += 1;
    }
    return { missingIdentity: missing, withoutCourses: noCourses, withoutAvailability: noAvail };
  }, [teachers.data]);

  const copyMobilesForSms = async () => {
    const mobiles = [...new Set(rows.map((t) => t.mobile?.trim()).filter(Boolean) as string[])];
    if (mobiles.length === 0) {
      setNotice("هیچ شماره موبایلی برای این فهرست ثبت نشده است.");
      return;
    }
    try {
      await navigator.clipboard.writeText(mobiles.join("\n"));
      setNotice(`${fa(mobiles.length)} شماره موبایل برای ارسال پیامک کپی شد.`);
    } catch {
      setNotice("کپی خودکار در این مرورگر ممکن نشد؛ از دکمهٔ خروجی CSV استفاده کنید.");
    }
  };

  const downloadSmsCsv = () => {
    const header = "نام,نام خانوادگی,گروه آموزشی,شماره موبایل";
    const lines = rows.map((t) =>
      [t.first_name, t.last_name, t.department ?? "", t.mobile ?? ""]
        .map((v) => `"${String(v).replace(/"/g, '""')}"`)
        .join(",")
    );
    const blob = new Blob(["\uFEFF" + [header, ...lines].join("\n")], {
      type: "text/csv;charset=utf-8;"
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "teachers-missing-availability.csv";
    a.click();
    URL.revokeObjectURL(url);
  };
  const show = useMemo(() => rows.slice(0, shown), [rows, shown]);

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
      faculty_id: teacher.faculty_id, rank: teacher.rank ?? "",
      employment: teacher.employment ?? "", email: teacher.email ?? "",
      mobile: teacher.mobile ?? "",
      max_sessions_per_week: teacher.max_sessions_per_week,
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
              <button className="btn btn-outline btn-sm" onClick={() => setShowGolestan(true)}>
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

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="اساتید ثبت‌شده" value={fa(teachers.data?.length ?? 0)} />
        <button
          type="button"
          className="text-right cursor-pointer"
          onClick={() => { setViewMode("table"); setFilter("no-availability"); setShown(PAGE); }}
        >
          <Stat label="بدون زمان‌بندی (نیازمند پیامک)" value={fa(withoutAvailability)} tone="warning" />
        </button>
        <Stat label="بدون شناسه (شمارهٔ استادی/کد ملی)" value={fa(missingIdentity)} tone="warning" />
        <Stat label="بدون درس تعریف‌شده" value={fa(withoutCourses)} tone="warning" />
      </div>

      {notice && (
        <div className="alert alert-info alert-soft py-2 text-sm">
          <span>{notice}</span>
          <button className="btn btn-ghost btn-xs" onClick={() => setNotice(null)}>×</button>
        </div>
      )}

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
                  onClick={() => { setFilter(item.key); setShown(PAGE); }}
                >
                  {item.label}
                </button>
              ))}
            </div>
            <div className="flex-1" />
            <span className="text-xs text-base-content/60">
              {fa(show.length)} از {fa(rows.length)} استاد
              {rows.length > show.length ? ` (نمایش ${fa(PAGE)}تایی)` : ""}
            </span>
          </div>

          {filter === "no-availability" && rows.length > 0 && (
            <div className="alert alert-warning alert-soft py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm">
              <span>
                {fa(rows.length)} استاد فعال هنوز زمان حضور خود را برای ترم فعال ثبت نکرده‌اند
                ({fa(rows.filter((t) => Boolean(t.mobile?.trim())).length)} نفر دارای شماره موبایل).
              </span>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn btn-xs btn-warning" onClick={copyMobilesForSms}>
                  کپی شماره‌های موبایل برای پیامک
                </button>
                <button type="button" className="btn btn-xs btn-outline" onClick={downloadSmsCsv}>
                  خروجی CSV برای پیامک
                </button>
              </div>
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
                {show.map((teacher) => (
                  <tr key={teacher.id}>
                    <td>
                      <div className="font-medium">{teacher.first_name} {teacher.last_name}</div>
                      {teacher.department && (
                        <div className="text-xs text-base-content/50">{teacher.department}</div>
                      )}
                      {(teacher.rank || teacher.employment) && (
                        <div className="text-[11px] text-base-content/40">
                          {[teacher.rank, teacher.employment].filter(Boolean).join(" — ")}
                        </div>
                      )}
                      {teacher.mobile && (
                        <div className="text-[11px] font-mono text-base-content/60 mt-0.5">
                          📱 {fa(teacher.mobile)}
                        </div>
                      )}
                      {teacher.is_active && (teacher.availability_windows ?? 0) === 0 && (
                        <span className="badge badge-warning badge-outline badge-xs mt-1 me-1">بدون زمان‌بندی</span>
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
                            setDeleteTarget(teacher);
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

          {rows.length > show.length && (
            <div className="flex justify-center pt-1">
              <button
                className="btn btn-outline btn-sm"
                onClick={() => setShown((value) => value + PAGE)}
              >
                نمایش {fa(Math.min(PAGE, rows.length - show.length))} استاد بعدی
                ({fa(rows.length - show.length)} باقی‌مانده)
              </button>
            </div>
          )}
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
            <div className="sm:col-span-2">
              <p className="mb-2 text-xs font-medium text-base-content/60">
                اطلاعات تکمیلی — از گزارش ۱۱۳۱ گلستان پر می‌شود و ویرایش دستی هم مجاز است.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="مرتبهٔ علمی">
                  <input className="input input-bordered input-sm w-full"
                         placeholder="مثلاً استادیار"
                         value={draft.rank ?? ""}
                         onChange={(e) => setDraft({ ...draft, rank: e.target.value })} />
                </Field>
                <Field label="وضعیت استخدام">
                  <input className="input input-bordered input-sm w-full"
                         placeholder="مثلاً رسمی قطعی"
                         value={draft.employment ?? ""}
                         onChange={(e) => setDraft({ ...draft, employment: e.target.value })} />
                </Field>
                <Field label="رایانامه">
                  <input className="input input-bordered input-sm w-full" dir="ltr"
                         type="email" placeholder="name@example.ac.ir"
                         value={draft.email ?? ""}
                         onChange={(e) => setDraft({ ...draft, email: e.target.value })} />
                </Field>
                <Field label="تلفن همراه">
                  <input className="input input-bordered input-sm w-full font-mono" dir="ltr"
                         placeholder="09xxxxxxxxx"
                         value={draft.mobile ?? ""}
                         onChange={(e) => setDraft({ ...draft, mobile: e.target.value })} />
                </Field>
              </div>
            </div>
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

      <GolestanSyncDialog
        open={showGolestan}
        onClose={() => setShowGolestan(false)}
        onApplied={refresh}
      />

      {deleteTarget && (
        <div className="modal modal-open" role="dialog" aria-modal="true">
          <div className="modal-box max-w-sm">
            <h3 className="font-bold text-base">حذف استاد</h3>
            <p className="py-3 text-sm">
              آیا از حذف استاد «{deleteTarget.first_name} {deleteTarget.last_name}» مطمئن هستید؟
            </p>
            <div className="modal-action">
              <button className="btn btn-ghost btn-sm" onClick={() => setDeleteTarget(null)}>
                انصراف
              </button>
              <button
                className="btn btn-error btn-sm"
                disabled={remove.isPending}
                onClick={() => {
                  remove.mutate(deleteTarget.id);
                  setDeleteTarget(null);
                }}
              >
                حذف
              </button>
            </div>
          </div>
          <div className="modal-backdrop" onClick={() => setDeleteTarget(null)} />
        </div>
      )}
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