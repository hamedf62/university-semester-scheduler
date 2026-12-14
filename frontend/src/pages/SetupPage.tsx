import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import {
  api, type Course, type Group, type Program, type TeacherOverview
} from "../lib/api";
import { TeacherAvailabilityPanel } from "../components/TeacherAvailabilityPanel";
import { fa } from "../lib/format";
import { todayJalali } from "../lib/jalali";
import { canEditContent, useMe } from "../lib/roles";

type Link = { course_id: number; teacher_id: number | null };

export function SetupPage() {
  const { projectId } = useParams();
  const pid = Number(projectId);
  const me = useMe();
  const editable = canEditContent(me);
  const queryClient = useQueryClient();

  const programs = useQuery({ queryKey: ["programs"], queryFn: () => api.listAll<Program>("programs") });
  const [programId, setProgramId] = useState<number | null>(null);
  useEffect(() => {
    if (programId === null && programs.data?.items.length) setProgramId(programs.data.items[0].id);
  }, [programs.data, programId]);

  const cohorts = useQuery({
    queryKey: ["cohorts", programId],
    queryFn: () => api.cohorts(programId!),
    enabled: programId !== null
  });

  const [rows, setRows] = useState<{ entry_year: number; entry_semester: number; population: number }[]>([]);
  useEffect(() => {
    if (cohorts.data) {
      setRows(cohorts.data.map((g) => ({
        entry_year: g.entry_year, entry_semester: g.entry_semester, population: g.population
      })));
    }
  }, [cohorts.data]);

  const saveCohorts = useMutation({
    mutationFn: () => api.bulkCohorts(programId!, rows.filter((r) => r.entry_year > 1300)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["cohorts", programId] });
      await queryClient.invalidateQueries({ queryKey: ["groups"] });
      setNotice("گروه‌های دانشجویی ذخیره شد.");
    }
  });

  const recentYear = useMemo(() => Number(todayJalali().split("/")[0]) || 1404, []);
  const suggestions = [recentYear, recentYear - 1, recentYear - 2, recentYear - 3]
    .flatMap((year) => [1, 2].map((semester) => ({ year, semester })))
    .filter((s) => !rows.some((r) => r.entry_year === s.year && r.entry_semester === s.semester));

  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api.listAll<Course>("courses") });
  const groups = useQuery({ queryKey: ["groups"], queryFn: () => api.listAll<Group>("groups") });
  // دروسِ هر استاد در همین ترم خوانده می‌شود، نه درس‌های همهٔ ترم‌ها؛ وگرنه
  // شمارش‌ها و «بدون درس» در صفحهٔ یک ترم گمراه‌کننده می‌شود.
  const teachers = useQuery({
    queryKey: ["teachers-overview", pid],
    queryFn: () => api.teacherOverview({ project_id: pid })
  });
  const termTeachers = useQuery({ queryKey: ["project-teachers", pid], queryFn: () => api.projectTeachers(pid) });
  const readiness = useQuery({ queryKey: ["readiness", pid], queryFn: () => api.readiness(pid) });

  const [notice, setNotice] = useState<string | null>(null);
  const [openTeacher, setOpenTeacher] = useState<number | null>(null);

  const courseById = useMemo(() => {
    const map = new Map<number, Course>();
    for (const course of courses.data?.items ?? []) map.set(course.id, course);
    return map;
  }, [courses.data]);
  const programGroups = useMemo(
    () => (groups.data?.items ?? []).filter((g) => g.program_id === programId),
    [groups.data, programId]
  );

  /* ── دروس هر گروه + استاد همان درس ─────────────────────────────── */
  const saved = useQuery({
    queryKey: ["cohort-courses", pid, programId],
    queryFn: () => api.cohortCourses(pid, programId!),
    enabled: programId !== null
  });
  const [links, setLinks] = useState<Record<number, Link[]>>({});
  useEffect(() => {
    const next: Record<number, Link[]> = {};
    for (const row of saved.data ?? []) {
      next[row.group_id] = [...(next[row.group_id] ?? []), { course_id: row.course_id, teacher_id: row.teacher_id }];
    }
    setLinks(next);
  }, [saved.data]);

  /** استادان مجاز برای یک درس — قابلیت تدریس باید قبلاً ثبت شده باشد. */
  const capableByCourse = useMemo(() => {
    const map = new Map<number, TeacherOverview[]>();
    for (const t of teachers.data ?? []) {
      if (!t.is_active) continue;
      for (const cid of t.course_ids) {
        const list = map.get(cid);
        if (list) list.push(t);
        else map.set(cid, [t]);
      }
    }
    return map;
  }, [teachers.data]);
  const capableFor = (courseId: number) => capableByCourse.get(courseId) ?? [];

  const setLink = (groupId: number, updater: (list: Link[]) => Link[]) =>
    setLinks((prev) => ({ ...prev, [groupId]: updater(prev[groupId] ?? []) }));

  const saveLinks = useMutation({
    mutationFn: async () => {
      const payload: { group_id: number; course_id: number; teacher_id: number; population: number }[] = [];
      const problems: string[] = [];
      for (const group of programGroups) {
        for (const link of links[group.id] ?? []) {
          if (!link.teacher_id) {
            problems.push(`${group.name}: «${courseById.get(link.course_id)?.name ?? link.course_id}» استاد ندارد`);
            continue;
          }
          payload.push({
            group_id: group.id, course_id: link.course_id,
            teacher_id: link.teacher_id, population: group.population
          });
        }
      }
      if (problems.length) {
        throw new Error(`هر درس باید استاد داشته باشد: ${problems.slice(0, 3).join("؛ ")}`);
      }
      return api.saveCohortCourses(pid, programId!, payload);
    },
    onSuccess: async () => {
      setNotice("دروس گروه‌ها و استاد هر درس ذخیره شد.");
      await queryClient.invalidateQueries({ queryKey: ["cohort-courses", pid, programId] });
      await queryClient.invalidateQueries({ queryKey: ["readiness", pid] });
    }
  });

  const generate = useMutation({
    mutationFn: () => api.generateSections(pid, programId, false),
    onSuccess: async (result) => {
      setNotice(`${fa(result.created)} گروه درس ساخته شد.`);
      await queryClient.invalidateQueries({ queryKey: ["sections", pid] });
      await queryClient.invalidateQueries({ queryKey: ["precheck", pid] });
      await queryClient.invalidateQueries({ queryKey: ["readiness", pid] });
    },
    onError: (error: Error) => setNotice(error.message)
  });

  /* ── اساتید این ترم ───────────────────────────────────────────── */
  const [pickTeacher, setPickTeacher] = useState<number | "">("");
  const addTeachers = useMutation({
    mutationFn: (ids: number[]) => api.addProjectTeachers(pid, ids),
    onSuccess: async (result) => {
      setPickTeacher("");
      setNotice(`${fa(result.added)} استاد به این ترم افزوده شد.`);
      await queryClient.invalidateQueries({ queryKey: ["project-teachers", pid] });
      await queryClient.invalidateQueries({ queryKey: ["readiness", pid] });
    },
    onError: (error: Error) => setNotice(error.message)
  });
  const removeTeacher = useMutation({
    mutationFn: (id: number) => api.removeProjectTeacher(pid, id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["project-teachers", pid] });
      await queryClient.invalidateQueries({ queryKey: ["readiness", pid] });
    },
    onError: (error: Error) => setNotice(error.message)
  });
  const addAllCapable = useMutation({
    mutationFn: () => api.addProjectTeachers(pid, (teachers.data ?? []).filter((t) => t.is_active).map((t) => t.id)),
    onSuccess: async (result) => {
      setNotice(`${fa(result.added)} استاد به این ترم افزوده شد.`);
      await queryClient.invalidateQueries({ queryKey: ["project-teachers", pid] });
      await queryClient.invalidateQueries({ queryKey: ["readiness", pid] });
    },
    onError: (error: Error) => setNotice(error.message)
  });

  const enrolled = termTeachers.data ?? [];
  const withoutHours = useMemo(() => enrolled.filter((t) => t.windows === 0).length, [enrolled]);
  const candidates = useMemo(() => {
    const enrolledIds = new Set(enrolled.map((row) => row.id));
    return (teachers.data ?? []).filter(
      (t: TeacherOverview) => t.is_active && !enrolledIds.has(t.id)
    );
  }, [teachers.data, enrolled]);

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">پیش‌نیازهای برنامه‌ریزی</h1>
          <p className="text-sm text-base-content/60">
            گام ۱ گروه‌های دانشجویی · گام ۲ دروس هر گروه با استاد همان درس · گام ۳ اساتید این ترم و ساعت حضور
          </p>
        </div>
        <div className="flex gap-2">
          <Link className="btn btn-sm btn-outline" to="/teachers">مدیریت اساتید</Link>
          <Link className="btn btn-sm btn-outline" to={`/projects/${pid}`}>بخش‌ها و اجرا</Link>
        </div>
      </div>

      {readiness.data && (
        <div className="flex flex-wrap gap-2">
          <Chip label="اساتید این ترم" value={fa(readiness.data.teachers)} />
          <Chip label="با ساعت حضور" value={fa(readiness.data.teachers_with_hours)}
                tone={readiness.data.teachers_with_hours < readiness.data.teachers ? "warning" : "ok"} />
          <Chip label="درس‌های گروه‌ها" value={fa(readiness.data.cohort_courses)} />
          <Chip label="گروه درس بدون استاد" value={fa(readiness.data.sections_without_teacher)}
                tone={readiness.data.sections_without_teacher > 0 ? "error" : "ok"} />
        </div>
      )}

      {notice && (
        <div className="alert alert-info alert-soft py-2 text-sm">
          <span>{notice}</span>
          <button className="btn btn-ghost btn-xs" onClick={() => setNotice(null)}>×</button>
        </div>
      )}

      <div className="flex items-end gap-3">
        <label className="form-control w-72">
          <span className="label-text mb-1">رشته</span>
          <select className="select select-bordered select-sm" value={programId ?? ""}
                  onChange={(e) => setProgramId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">انتخاب رشته</option>
            {(programs.data?.items ?? []).map((program) => (
              <option key={program.id} value={program.id}>{program.name} ({program.code})</option>
            ))}
          </select>
        </label>
        {saveCohorts.isError && <span className="text-error text-sm">{(saveCohorts.error as Error).message}</span>}
      </div>

      {/* گام ۱ */}
      <Step number={1} title="گروه‌های دانشجویی و تعداد دانشجو" hint="ورودی هر سال/نیمسال یک گروه است.">
        <div className="flex justify-end gap-2">
          <button className="btn btn-xs" disabled={!editable}
                  onClick={() => setRows([...rows, { entry_year: recentYear, entry_semester: 1, population: 20 }])}>
            + ردیف
          </button>
          <button className="btn btn-xs btn-primary" disabled={!editable || programId === null || saveCohorts.isPending}
                  onClick={() => saveCohorts.mutate()}>
            ذخیره گروه‌ها
          </button>
        </div>
        <table className="table table-sm">
          <thead>
            <tr><th>سال ورود</th><th>نیمسال</th><th>تعداد دانشجو</th><th>کد گروه</th><th /></tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={index}>
                <td>
                  <input type="number" className="input input-xs input-bordered w-24" value={row.entry_year}
                         onChange={(e) => {
                           const next = [...rows];
                           next[index] = { ...row, entry_year: Number(e.target.value) };
                           setRows(next);
                         }} />
                </td>
                <td>
                  <select className="select select-xs select-bordered" value={row.entry_semester}
                          onChange={(e) => {
                            const next = [...rows];
                            next[index] = { ...row, entry_semester: Number(e.target.value) };
                            setRows(next);
                          }}>
                    <option value={1}>۱</option>
                    <option value={2}>۲</option>
                  </select>
                </td>
                <td>
                  <input type="number" className="input input-xs input-bordered w-24" value={row.population}
                         onChange={(e) => {
                           const next = [...rows];
                           next[index] = { ...row, population: Number(e.target.value) };
                           setRows(next);
                         }} />
                </td>
                <td className="font-mono text-xs">{fa(String(row.entry_year).slice(1))}{fa(row.entry_semester)}</td>
                <td>
                  <button className="btn btn-xs btn-ghost text-error" disabled={!editable}
                          onClick={() => setRows(rows.filter((_, i) => i !== index))}>حذف</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {suggestions.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-base-content/60">افزودن سریع:</span>
            {suggestions.map((s) => (
              <button key={`${s.year}-${s.semester}`} className="btn btn-xs btn-ghost" disabled={!editable}
                      onClick={() => setRows([...rows, { entry_year: s.year, entry_semester: s.semester, population: 20 }])}>
                {fa(String(s.year).slice(1))}{fa(s.semester)}
              </button>
            ))}
          </div>
        )}
      </Step>

      {/* گام ۲ */}
      <Step number={2} title="دروس هر گروه و استاد همان درس"
            hint="هر درس الزاماً یک استاد دارد که قبلاً در صفحهٔ اساتید برای آن درس تعریف شده است.">
        <div className="flex flex-wrap justify-end gap-2">
          <button className="btn btn-xs btn-primary" disabled={!editable || programId === null || saveLinks.isPending}
                  onClick={() => saveLinks.mutate()}>
            ذخیره دروس گروه‌ها
          </button>
          <button className="btn btn-xs btn-secondary" disabled={programId === null || generate.isPending}
                  onClick={() => generate.mutate()}>
            ساخت گروه‌های درس
          </button>
        </div>
        {saveLinks.isError && (
          <div className="alert alert-error alert-soft py-2 text-sm">{(saveLinks.error as Error).message}</div>
        )}

        {(saved.data ?? []).length === 0 && (
          <p className="rounded-box bg-base-200 p-3 text-xs text-base-content/70">
            برای هر گروه، درس‌ها را از فهرست انتخاب کنید و برای هر درس استاد همان درس را مشخص کنید.
          </p>
        )}

        <div className="grid gap-3 md:grid-cols-2">
          {programGroups.map((group) => {
            const list = links[group.id] ?? [];
            const used = new Set(list.map((l) => l.course_id));
            return (
              <div key={group.id} className="rounded-box border border-base-300 p-3">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-medium">{group.name}</span>
                  <span className="badge badge-ghost badge-sm">{fa(group.population)} نفر</span>
                </div>

                <div className="space-y-1.5">
                  {list.map((link, index) => {
                    const options = capableFor(link.course_id);
                    return (
                      <div key={`${link.course_id}-${index}`} className="flex flex-wrap items-center gap-1.5">
                        <span className="badge badge-primary badge-sm">
                          {courseById.get(link.course_id)?.name ?? link.course_id}
                          <button className="ml-1" disabled={!editable}
                                  onClick={() => setLink(group.id, (l) => l.filter((_, i) => i !== index))}>×</button>
                        </span>
                        <select className="select select-xs select-bordered flex-1 min-w-[10rem]"
                                disabled={!editable}
                                value={link.teacher_id ?? ""}
                                onChange={(e) =>
                                  setLink(group.id, (l) =>
                                    l.map((item, i) =>
                                      i === index ? { ...item, teacher_id: e.target.value ? Number(e.target.value) : null } : item
                                    )
                                  )
                                }>
                          <option value="">— استاد را انتخاب کنید —</option>
                          {options.map((teacher) => (
                            <option key={teacher.id} value={teacher.id}>{teacher.first_name} {teacher.last_name}</option>
                          ))}
                        </select>
                        {options.length === 0 && (
                          <span className="badge badge-warning badge-xs">
                            استادی برای این درس تعریف نشده
                          </span>
                        )}
                      </div>
                    );
                  })}
                  {list.length === 0 && <p className="text-xs text-base-content/50">درسی انتخاب نشده است.</p>}
                </div>

                <select className="select select-bordered select-xs mt-2 w-full" disabled={!editable}
                        value=""
                        onChange={(e) => {
                          const courseId = Number(e.target.value);
                          if (!courseId) return;
                          const options = capableFor(courseId);
                          setLink(group.id, (l) => [
                            ...l,
                            { course_id: courseId, teacher_id: options.length === 1 ? options[0].id : null }
                          ]);
                          e.target.value = "";
                        }}>
                  <option value="">افزودن درس…</option>
                  {(courses.data?.items ?? []).filter((course) => !used.has(course.id)).map((course) => (
                    <option key={course.id} value={course.id}>{course.name} ({course.code})</option>
                  ))}
                </select>
              </div>
            );
          })}
        </div>
      </Step>

      {/* گام ۳ */}
      <Step number={3} title="اساتید این ترم و ساعت حضور"
            hint="هر استاد در هر ترم انتخاب می‌شود و زمان‌های حضور او باید پیش از برنامه‌ریزی ثبت شود.">
        <div className="flex flex-wrap items-end gap-2">
          <label className="form-control w-72">
            <span className="label-text mb-1">افزودن استاد به این ترم</span>
            <select className="select select-bordered select-sm" value={pickTeacher} disabled={!editable}
                    onChange={(e) => setPickTeacher(e.target.value ? Number(e.target.value) : "")}>
              <option value="">انتخاب از فهرست اساتید…</option>
              {candidates.map((teacher) => (
                <option key={teacher.id} value={teacher.id}>
                  {teacher.first_name} {teacher.last_name}
                  {teacher.code ? ` — ${fa(teacher.code)}` : ""}
                </option>
              ))}
            </select>
          </label>
          <button className="btn btn-sm btn-primary" disabled={!editable || pickTeacher === "" || addTeachers.isPending}
                  onClick={() => addTeachers.mutate([Number(pickTeacher)])}>
            افزودن
          </button>
          <button className="btn btn-sm btn-ghost" disabled={!editable || candidates.length === 0 || addAllCapable.isPending}
                  onClick={() => addAllCapable.mutate()}>
            افزودن همهٔ اساتید فعال
          </button>
          <div className="flex-1" />
          <span className={`badge ${withoutHours > 0 ? "badge-warning" : "badge-success"} badge-sm`}>
            {withoutHours > 0
              ? `${fa(withoutHours)} استاد بدون ساعت حضور`
              : "همهٔ اساتید ساعت حضور دارند"}
          </span>
        </div>

        <div className="divide-y divide-base-200">
          {enrolled.map((teacher) => (
            <div key={teacher.id} className="py-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{teacher.first_name} {teacher.last_name}</span>
                <span className="font-mono text-xs text-base-content/50">
                  {teacher.code ? fa(teacher.code) : teacher.national_code ? fa(teacher.national_code) : "بدون شناسه"}
                </span>
                <span className={`badge badge-sm ${teacher.windows > 0 ? "badge-success" : "badge-warning"}`}>
                  {teacher.windows > 0 ? `${fa(teacher.windows)} پنجرهٔ حضور` : "ساعت حضور ثبت نشده"}
                </span>
                <span className="badge badge-ghost badge-sm">{fa(teacher.sections)} گروه درس</span>
                <button className="btn btn-xs btn-outline mr-auto"
                        onClick={() => setOpenTeacher(openTeacher === teacher.id ? null : teacher.id)}>
                  {openTeacher === teacher.id ? "بستن" : "ثبت ساعت حضور"}
                </button>
                <button className="btn btn-xs btn-ghost text-error" disabled={!editable}
                        onClick={() => removeTeacher.mutate(teacher.id)}>حذف از ترم</button>
              </div>
              {openTeacher === teacher.id && (
                <div className="mt-2 rounded-box bg-base-200/60 p-3">
                  <TeacherAvailabilityPanel projectId={pid} teacherId={teacher.id} />
                </div>
              )}
            </div>
          ))}
          {enrolled.length === 0 && (
            <p className="py-3 text-sm text-base-content/60">
              هنوز استادی برای این ترم انتخاب نشده است.
            </p>
          )}
        </div>
      </Step>
    </section>
  );
}

function Step({ number, title, hint, children }: {
  number: number; title: string; hint: string; children: ReactNode;
}) {
  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body gap-3 p-4">
        <div className="flex items-start gap-3">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-primary text-xs font-bold text-primary-content">
            {fa(number)}
          </span>
          <div>
            <h2 className="font-bold leading-7">{title}</h2>
            <p className="text-xs text-base-content/60">{hint}</p>
          </div>
        </div>
        {children}
      </div>
    </div>
  );
}

function Chip({ label, value, tone = "default" }: {
  label: string; value: string; tone?: "default" | "ok" | "warning" | "error";
}) {
  const color =
    tone === "ok" ? "border-success/40 text-success"
    : tone === "warning" ? "border-warning/50 text-warning"
    : tone === "error" ? "border-error/50 text-error"
    : "border-base-300 text-base-content/70";
  return (
    <span className={`rounded-full border px-3 py-1 text-xs ${color}`}>
      {label}: <b>{value}</b>
    </span>
  );
}