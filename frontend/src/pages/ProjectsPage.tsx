import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, type Faculty, type Project, type Term } from "../lib/api";
import { fa } from "../lib/format";
import { canPlan, useMe } from "../lib/roles";

export function ProjectsPage() {
  const planner = canPlan(useMe());
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [termId, setTermId] = useState<number | null>(null);
  const [facultyId, setFacultyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const terms = useQuery({ queryKey: ["terms"], queryFn: api.terms });
  const faculties = useQuery({ queryKey: ["faculties"], queryFn: () => api.list<Faculty>("faculties", { size: 50 }) });

  const create = useMutation({
    mutationFn: () =>
      api.create<Project>("projects", { name, term_id: termId, faculty_id: facultyId, description: "", is_active: true }),
    onSuccess: async () => {
      setName("");
      setFacultyId(null);
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
    onError: (err: Error) => setError(err.message)
  });

  const submit = () => {
    if (!name.trim()) return setError("نام پروژه الزامی است.");
    if (!termId) return setError("نیمسال را انتخاب کنید.");
    create.mutate();
  };

  const rows: Project[] = projects.data ?? [];
  const termById = new Map<number, Term>((terms.data ?? []).map((term) => [term.id, term]));
  const facultyById = new Map<number, Faculty>((faculties.data?.items ?? []).map((f) => [f.id, f]));

  return (
    <section className="space-y-6">
      <div className="flex items-end justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold">{planner ? "پروژه‌های برنامه‌ریزی" : "ترم‌ها"}</h1>
          <p className="text-sm text-base-content/60">
            {planner ? "برای ساخت برنامه، پروژهٔ یک نیمسال را ایجاد یا انتخاب کنید." : "برای بررسی پیش‌نیازها و مشاهدهٔ برنامه، یک ترم را انتخاب کنید."}
          </p>
        </div>
        {planner && <div className="flex flex-wrap gap-2 items-end">
          <label className="form-control w-56">
            <span className="label-text mb-1">نام پروژه</span>
            <input
              className="input input-bordered input-sm"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="برنامه نیمسال ۱۴۰۵-۱"
            />
          </label>
          <label className="form-control w-40">
            <span className="label-text mb-1">نیمسال</span>
            <select
              className="select select-bordered select-sm"
              value={termId ?? ""}
              onChange={(event) => setTermId(event.target.value ? Number(event.target.value) : null)}
            >
              <option value="">انتخاب کنید</option>
              {(terms.data ?? []).map((term) => (
                <option key={term.id} value={term.id}>{term.code}</option>
              ))}
            </select>
          </label>
          <label className="form-control w-48">
            <span className="label-text mb-1">دانشکده</span>
            <select
              className="select select-bordered select-sm"
              value={facultyId ?? ""}
              onChange={(event) => setFacultyId(event.target.value ? Number(event.target.value) : null)}
            >
              <option value="">کل دانشگاه (همه دانشکده‌ها)</option>
              {(faculties.data?.items ?? []).map((f) => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
          </label>
          <button className="btn btn-primary btn-sm" onClick={submit} disabled={create.isPending}>
            ایجاد
          </button>
        </div>}
      </div>

      {error && <p className="text-error text-sm">{error}</p>}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {rows.map((project) => (
          <ProjectCard
            key={project.id}
            project={project}
            termCode={termById.get(project.term_id)?.code ?? String(project.term_id)}
            facultyName={project.faculty_id ? facultyById.get(project.faculty_id)?.name : undefined}
          />
        ))}
        {projects.isSuccess && rows.length === 0 && (
          <div className="col-span-full card bg-base-100 shadow p-10 text-center text-base-content/60">
            {planner ? "هنوز پروژه‌ای ساخته نشده است. ابتدا یک نیمسال ثبت کنید، سپس پروژه بسازید." : "هنوز ترمی برای مشاهده در دسترس نیست."}
          </div>
        )}
      </div>
    </section>
  );
}

function ProjectCard({ project, termCode, facultyName }: { project: Project; termCode: string; facultyName?: string }) {
  const latest = useQuery({
    queryKey: ["latestRun", project.id],
    queryFn: () => api.latestRun(project.id)
  });
  const metrics = latest.data?.metrics;
  const ready = Boolean(latest.data);
  const complete = metrics ? metrics.scheduled_sessions >= metrics.total_sessions && metrics.total_sessions > 0 : false;

  return (
    <div className="card bg-base-100 shadow transition hover:shadow-lg">
      <div className="card-body p-5 gap-3">
        <div className="flex items-start justify-between gap-2">
          <h2 className="font-bold leading-snug">{project.name}</h2>
          <div className="flex gap-1 shrink-0">
            <span className="badge badge-outline badge-sm whitespace-nowrap">{termCode}</span>
            {facultyName && <span className="badge badge-primary badge-outline badge-sm whitespace-nowrap">{facultyName}</span>}
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <span className={`badge badge-sm ${ready ? (complete ? "badge-success" : "badge-warning") : "badge-ghost"}`}>
            {ready ? (complete ? "برنامه کامل" : "برنامهٔ ناقص") : "بدون اجرا"}
          </span>
          {metrics && (
            <>
              <span className="badge badge-sm badge-outline">{fa(metrics.scheduled_sessions)} جلسه</span>
              <span className="badge badge-sm badge-outline">وقفهٔ استاد {fa(metrics.teacher_gap_hours)}</span>
            </>
          )}
        </div>

        <p className="text-sm text-base-content/60 min-h-5">{project.description || "بدون توضیح"}</p>

        <div className="flex gap-2 flex-wrap mt-auto">
          <Link className="btn btn-sm btn-primary" to={`/projects/${project.id}`}>
            ورود به فضای کار
          </Link>
          <Link className="btn btn-sm btn-ghost" to={`/projects/${project.id}/setup`}>پیش‌نیازها</Link>
        </div>
      </div>
    </div>
  );
}