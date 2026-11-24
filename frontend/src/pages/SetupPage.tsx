import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, type Course, type Group, type Program, type Teacher } from "../lib/api";
import { TeacherAvailabilityPanel } from "../components/TeacherAvailabilityPanel";

export function SetupPage() {
  const { projectId } = useParams();
  const pid = Number(projectId);
  const queryClient = useQueryClient();

  const programs = useQuery({
    queryKey: ["programs"],
    queryFn: () => api.list<Program>("programs", { size: 200 })
  });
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
      setRows(
        cohorts.data.map((g) => ({
          entry_year: g.entry_year,
          entry_semester: g.entry_semester,
          population: g.population
        }))
      );
    }
  }, [cohorts.data]);

  const saveCohorts = useMutation({
    mutationFn: () => api.bulkCohorts(programId!, rows.filter((r) => r.entry_year > 1300)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["cohorts", programId] });
      await queryClient.invalidateQueries({ queryKey: ["groups"] });
    }
  });

  const recentYear = 1404;
  const suggestions = [recentYear, recentYear - 1, recentYear - 2, recentYear - 3]
    .flatMap((year) => [1, 2].map((semester) => ({ year, semester })))
    .filter((s) => !rows.some((r) => r.entry_year === s.year && r.entry_semester === s.semester));

  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api.list<Course>("courses", { size: 500 }) });
  const teachers = useQuery({ queryKey: ["teachers"], queryFn: () => api.list<Teacher>("teachers", { size: 500 }) });
  const groups = useQuery({ queryKey: ["groups"], queryFn: () => api.list<Group>("groups", { size: 500 }) });

  const [teacherPick, setTeacherPick] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const programGroups = useMemo(
    () => (groups.data?.items ?? []).filter((g) => g.program_id === programId),
    [groups.data, programId]
  );

  const [links, setLinks] = useState<Record<number, number[]>>({});
  const setCourseFor = (groupCode: string, groupId: number, courseId: number) => {
    setLinks((prev) => {
      const next = { ...prev };
      const list = next[groupId] ?? [];
      next[groupId] = list.includes(courseId) ? list.filter((c) => c !== courseId) : [...list, courseId];
      return next;
    });
  };

  const saveLinks = useMutation({
    mutationFn: async () => {
      const payload: { group_id: number; course_id: number; population: number }[] = [];
      for (const group of programGroups) {
        const chosen = links[group.id] ?? [];
        for (const courseId of chosen) {
          payload.push({ group_id: group.id, course_id: courseId, population: group.population });
        }
      }
      const response = await fetch(
        `${import.meta.env.VITE_API_BASE ?? "/api"}/expert/cohort-courses`,
        {
          method: "PUT",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ project_id: pid, program_id: programId, rows: payload })
        }
      );
      if (!response.ok) throw new Error(await response.text());
      return response.json();
    },
    onSuccess: () => setLinks({})
  });

  return (
    <section className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold">پیش‌نیازهای برنامه‌ریزی</h1>
          <p className="text-sm text-base-content/60">
            گروه‌های ورودی، دروس هر گروه و زمان‌های حضور اساتید
          </p>
        </div>
        <Link className="btn btn-sm btn-outline" to={`/projects/${pid}`}>بخش‌ها و اجرا</Link>
      </div>

      <div className="flex items-end gap-3">
        <label className="form-control w-72">
          <span className="label-text mb-1">رشته</span>
          <select className="select select-bordered" value={programId ?? ""}
                  onChange={(e) => setProgramId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">انتخاب رشته</option>
            {(programs.data?.items ?? []).map((program) => (
              <option key={program.id} value={program.id}>{program.name} ({program.code})</option>
            ))}
          </select>
        </label>
        {saveCohorts.isError && <span className="text-error text-sm">{(saveCohorts.error as Error).message}</span>}
      </div>

      <div className="card bg-base-100 shadow p-4 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-bold">گروه‌های ورودی و جمعیت</h2>
          <div className="flex gap-2">
            <button className="btn btn-xs" onClick={() => setRows([...rows, { entry_year: recentYear, entry_semester: 1, population: 20 }])}>
              + ردیف
            </button>
            <button className="btn btn-xs btn-primary" onClick={() => saveCohorts.mutate()}
                    disabled={programId === null || saveCohorts.isPending}>
              ذخیره
            </button>
          </div>
        </div>

        <table className="table table-sm">
          <thead>
            <tr><th>سال ورود</th><th>نیمسال ورود</th><th>جمعیت</th><th>کد تولیدی</th><th></th></tr>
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
                  <select className="select select-xs select-bordered"
                          value={row.entry_semester}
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
                <td className="font-mono text-xs">
                  {String(row.entry_year).slice(1)}{row.entry_semester}
                </td>
                <td>
                  <button className="btn btn-xs btn-ghost text-error"
                          onClick={() => setRows(rows.filter((_, i) => i !== index))}>حذف</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {suggestions.length > 0 && (
          <div className="flex flex-wrap gap-2 text-xs">
            <span className="text-base-content/60">افزودن سریع:</span>
            {suggestions.map((s) => (
              <button key={`${s.year}-${s.semester}`} className="btn btn-xs btn-ghost"
                      onClick={() => setRows([...rows, { entry_year: s.year, entry_semester: s.semester, population: 20 }])}>
                {String(s.year).slice(1)}{s.semester}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="card bg-base-100 shadow p-4 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="font-bold">دروس هر گروه</h2>
          <div className="flex gap-2">
            <button className="btn btn-xs btn-primary" onClick={() => saveLinks.mutate()}
                    disabled={programId === null || saveLinks.isPending}>
              ذخیره دروس
            </button>
            <button className="btn btn-xs btn-secondary"
                    onClick={async () => {
                      await api.generateSections(pid, programId, false).then((r) => setNotice(`‏${r.created} بخش ساخته شد`)).catch((e) => setNotice(e.message));
                      await queryClient.invalidateQueries({ queryKey: ["sections", pid] });
                      await queryClient.invalidateQueries({ queryKey: ["precheck", pid] });
                    }}
                    disabled={programId === null}>
              ساخت بخش‌ها
            </button>
            <button className="btn btn-xs btn-outline"
                    onClick={async () => {
                      await api.autoAssignTeachers(pid).then((r) => setNotice(`‏${r.assigned} بخش استاد گرفت`)).catch((e) => setNotice(e.message));
                      await queryClient.invalidateQueries({ queryKey: ["sections", pid] });
                      await queryClient.invalidateQueries({ queryKey: ["precheck", pid] });
                    }}>
              تخصیص خودکار استاد
            </button>
          </div>
        </div>
        {notice && <p className="text-xs text-success">{notice}</p>}
        <div className="grid gap-3 md:grid-cols-2">
          {programGroups.map((group) => (
            <div key={group.id} className="border border-base-300 rounded-lg p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-medium">{group.name}</span>
                <span className="badge badge-ghost">{group.population} نفر</span>
              </div>
              <select className="select select-bordered select-sm w-full"
                      onChange={(e) => {
                        const courseId = Number(e.target.value);
                        if (courseId) setCourseFor(group.code, group.id, courseId);
                        e.target.value = "";
                      }}>
                <option value="">افزودن درس…</option>
                {(courses.data?.items ?? []).map((course) => (
                  <option key={course.id} value={course.id}>{course.name}</option>
                ))}
              </select>
              <div className="flex flex-wrap gap-1">
                {(links[group.id] ?? []).map((courseId) => (
                  <span key={courseId} className="badge badge-primary gap-1">
                    {courses.data?.items.find((c) => c.id === courseId)?.name ?? courseId}
                    <button onClick={() => setCourseFor(group.code, group.id, courseId)}>×</button>
                  </span>
                ))}
                {(links[group.id] ?? []).length === 0 && (
                  <span className="text-xs text-base-content/50">درسی انتخاب نشده است.</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card bg-base-100 shadow p-4 space-y-4">
        <div className="flex items-end gap-3 flex-wrap">
          <h2 className="font-bold">زمان‌های حضور اساتید</h2>
          <div className="flex-1" />
          <label className="form-control w-64">
            <span className="label-text mb-1">استاد</span>
            <select className="select select-bordered select-sm" value={teacherPick ?? ""}
                    onChange={(e) => setTeacherPick(e.target.value ? Number(e.target.value) : null)}>
              <option value="">انتخاب کنید</option>
              {(teachers.data?.items ?? []).map((teacher) => (
                <option key={teacher.id} value={teacher.id}>{teacher.name}</option>
              ))}
            </select>
          </label>
        </div>
        {teacherPick !== null && <TeacherAvailabilityPanel projectId={pid} teacherId={teacherPick} />}
        {teacherPick === null && (
          <p className="text-sm text-base-content/60">
            یک استاد انتخاب کنید تا شبکهٔ زمانی و ورود سریع متن نمایش داده شود.
          </p>
        )}
      </div>
    </section>
  );
}
