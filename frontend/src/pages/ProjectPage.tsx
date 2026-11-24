import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api, type Course, type Group, type PrecheckItem, type Project,
  type Section, type Teacher
} from "../lib/api";

export function ProjectPage() {
  const { projectId } = useParams();
  const pid = Number(projectId);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const sections = useQuery({ queryKey: ["sections", pid], queryFn: () => api.sections(pid) });
  const precheck = useQuery({
    queryKey: ["precheck", pid],
    queryFn: () => api.precheck(pid),
    refetchOnMount: "always"
  });
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api.list<Course>("courses", { size: 500 }) });
  const teachers = useQuery({ queryKey: ["teachers"], queryFn: () => api.list<Teacher>("teachers", { size: 500 }) });
  const groups = useQuery({ queryKey: ["groups"], queryFn: () => api.list<Group>("groups", { size: 500 }) });
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });

  const [draft, setDraft] = useState({ course_id: "", teacher_id: "", population: "30", code: "01" });
  const [runId, setRunId] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);

  const createSection = useMutation({
    mutationFn: () =>
      api.createSection(pid, {
        course_id: Number(draft.course_id),
        teacher_id: draft.teacher_id ? Number(draft.teacher_id) : null,
        code: draft.code,
        population: Number(draft.population),
        meetings_override: null,
        required_room_type: null,
        week_parity: "both",
        notes: "",
        group_ids: []
      } as never),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["sections", pid] });
      await queryClient.invalidateQueries({ queryKey: ["precheck", pid] });
    }
  });

  const startRun = useMutation({
    mutationFn: () => api.startRun(pid),
    onSuccess: (data) => {
      setRunId(data.run_id);
      setRunError(null);
    },
    onError: (err: Error) => setRunError(err.message)
  });

  // نظارت بر پیشرفت
  const status = useQuery({
    queryKey: ["runStatus", runId],
    queryFn: () => api.runStatus(runId!),
    enabled: !!runId,
    refetchInterval: (query) => {
      const value = query.state.data;
      if (!value) return 700;
      return value.status === "completed" || value.status === "failed" ? false : 700;
    }
  });

  if (status.data?.status === "completed" && runId) {
    navigate(`/projects/${pid}/runs/${runId}`);
  }

  const blocking: PrecheckItem[] = (precheck.data ?? []).filter((p) => p.severity === "blocking");
  const warnings: PrecheckItem[] = (precheck.data ?? []).filter((p) => p.severity !== "blocking");
  const project = projects.data?.find((p) => p.id === pid);
  const courseName = (id: number) => courses.data?.items.find((c) => c.id === id)?.name ?? `#${id}`;
  const teacherName = (id: number | null) =>
    id ? teachers.data?.items.find((t) => t.id === id)?.name ?? `#${id}` : "—";

  return (
    <section className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold">{project?.name ?? "پروژه"}</h1>
          <p className="text-sm text-base-content/60">
            بخش‌های درسی، بررسی پیش‌نیازها و اجرای بهینه‌سازی
          </p>
        </div>
        <div className="flex gap-2">
          <Link className="btn btn-sm btn-outline" to={`/projects/${pid}/setup`}>پیش‌نیازها</Link>
          <Link className="btn btn-sm btn-ghost" to="/projects">بازگشت</Link>
        </div>
      </div>

      <div className="card bg-base-100 shadow p-4 space-y-3">
        <div className="flex items-center gap-3 flex-wrap">
          <h2 className="font-bold">وضعیت پیش‌نیازها</h2>
          <span className={`badge ${blocking.length ? "badge-error" : "badge-success"}`}>
            {blocking.length ? `${blocking.length} مانع` : "آماده اجرا"}
          </span>
          <button className="btn btn-xs" onClick={() => precheck.refetch()}>بازبینی</button>
        </div>
        {blocking.length > 0 && (
          <ul className="list-disc pr-6 text-sm text-error space-y-1">
            {blocking.slice(0, 8).map((p, i) => <li key={i}>{p.message}</li>)}
          </ul>
        )}
        {warnings.length > 0 && (
          <ul className="list-disc pr-6 text-sm text-warning space-y-1">
            {warnings.slice(0, 5).map((p, i) => <li key={i}>{p.message}</li>)}
          </ul>
        )}
      </div>

      <div className="card bg-base-100 shadow p-4 flex flex-wrap items-end gap-3">
        <label className="form-control w-64">
          <span className="label-text mb-1">درس</span>
          <select className="select select-bordered select-sm" value={draft.course_id}
                  onChange={(e) => setDraft({ ...draft, course_id: e.target.value })}>
            <option value="">انتخاب کنید</option>
            {(courses.data?.items ?? []).map((course) => (
              <option key={course.id} value={course.id}>
                {course.code} — {course.name} ({course.units} واحد)
              </option>
            ))}
          </select>
        </label>
        <label className="form-control w-52">
          <span className="label-text mb-1">استاد</span>
          <select className="select select-bordered select-sm" value={draft.teacher_id}
                  onChange={(e) => setDraft({ ...draft, teacher_id: e.target.value })}>
            <option value="">—</option>
            {(teachers.data?.items ?? []).map((teacher) => (
              <option key={teacher.id} value={teacher.id}>{teacher.name}</option>
            ))}
          </select>
        </label>
        <label className="form-control w-28">
          <span className="label-text mb-1">گروه درس</span>
          <input className="input input-bordered input-sm" value={draft.code}
                 onChange={(e) => setDraft({ ...draft, code: e.target.value })} />
        </label>
        <label className="form-control w-28">
          <span className="label-text mb-1">جمعیت</span>
          <input type="number" className="input input-bordered input-sm" value={draft.population}
                 onChange={(e) => setDraft({ ...draft, population: e.target.value })} />
        </label>
        <button className="btn btn-primary btn-sm" disabled={!draft.course_id || createSection.isPending}
                onClick={() => createSection.mutate()}>
          افزودن بخش
        </button>
        <div className="flex-1" />
        <button className="btn btn-success" onClick={() => startRun.mutate()}
                disabled={startRun.isPending || blocking.length > 0 || !!runId}>
          {runId ? "در حال اجرا…" : "اجرای بهینه‌سازی"}
        </button>
      </div>

      {runError && <p className="text-error">{runError}</p>}

      {runId && (
        <div className="card bg-base-100 shadow p-4 space-y-2">
          <div className="flex items-center gap-3">
            <progress className="progress progress-primary flex-1"
                      value={(status.data?.progress ?? 0) * 100} max={100} />
            <span className="text-sm w-56 text-left">
              {status.data?.status} · {status.data?.stage}
            </span>
          </div>
          {status.data?.error && <p className="text-error text-sm">{status.data.error}</p>}
        </div>
      )}

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra table-sm">
          <thead>
            <tr><th>#</th><th>درس</th><th>گروه</th><th>استاد</th><th>جمعیت</th><th>گروه‌های دانشجویی</th><th></th></tr>
          </thead>
          <tbody>
            {(sections.data ?? []).map((section: Section) => (
              <tr key={section.id}>
                <td>{section.id}</td>
                <td>{courseName(section.course_id)}</td>
                <td className="font-mono">{section.code}</td>
                <td>{teacherName(section.teacher_id)}</td>
                <td>{section.population}</td>
                <td>{section.group_ids.length} گروه</td>
                <td>
                  <button className="btn btn-xs btn-ghost text-error"
                          onClick={async () => {
                            await api.deleteSection(section.id);
                            await queryClient.invalidateQueries({ queryKey: ["sections", pid] });
                            await queryClient.invalidateQueries({ queryKey: ["precheck", pid] });
                          }}>
                    حذف
                  </button>
                </td>
              </tr>
            ))}
            {sections.isSuccess && (sections.data ?? []).length === 0 && (
              <tr><td colSpan={7} className="text-center py-6 text-base-content/60">
                بخشی ثبت نشده است.
              </td></tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-base-content/50">
        تعداد گروه‌های دانشجویی موجود: {groups.data?.total ?? 0}
      </p>
    </section>
  );
}
