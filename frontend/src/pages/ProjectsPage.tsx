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

  const activate = useMutation({
    mutationFn: (id: number) => api.activateProject(id),
    onSuccess: async () => {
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
  const activeProject = rows.find((p) => p.is_active) ?? null;
  const archivedProjects = rows.filter((p) => !p.is_active);
  const termById = new Map<number, Term>((terms.data ?? []).map((term) => [term.id, term]));
  const facultyById = new Map<number, Faculty>((faculties.data?.items ?? []).map((f) => [f.id, f]));

  return (
    <section className="space-y-6">
      <div className="flex items-end justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold">{planner ? "پروژه‌های برنامه‌ریزی" : "ترم‌ها"}</h1>
          <p className="text-sm text-base-content/60">
            {planner
              ? "در هر لحظه فقط یک پروژه فعال است؛ سایر پروژه‌ها آرشیو شده و غیرقابل تغییر (فقط خواندنی) هستند."
              : "پروژهٔ فعال برای ثبت و ویرایش باز است؛ برنامه‌های پیشین به‌صورت آرشیو قابل مشاهده‌اند."}
          </p>
        </div>
        {planner && (
          <div className="flex flex-wrap gap-2 items-end">
            <label className="form-control w-56">
              <span className="label-text mb-1">نام پروژه</span>
              <input
                className="input input-bordered input-sm"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="برنامه نیمسال ۱۴۰۵۱"
              />
            </label>
            <label className="form-control w-48">
              <span className="label-text mb-1">نیمسال</span>
              <select
                className="select select-bordered select-sm"
                value={termId ?? ""}
                onChange={(event) => setTermId(event.target.value ? Number(event.target.value) : null)}
              >
                <option value="">انتخاب کنید</option>
                {(terms.data ?? []).map((term) => (
                  <option key={term.id} value={term.id}>
                    {fa(term.code)}{term.semester_label ? ` — ${term.semester_label}` : ""}
                  </option>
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
          </div>
        )}
      </div>

      {error && <div className="alert alert-error py-2 text-sm">{error}</div>}

      {activeProject && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold">پروژهٔ فعال فعلی</h2>
            <span className="badge badge-success badge-sm">قابل ویرایش و برنامه‌ریزی</span>
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            <ProjectCard
              project={activeProject}
              term={termById.get(activeProject.term_id)}
              facultyName={activeProject.faculty_id ? facultyById.get(activeProject.faculty_id)?.name : undefined}
              planner={planner}
              activating={activate.isPending}
              onActivate={() => activate.mutate(activeProject.id)}
            />
          </div>
        </div>
      )}

      {archivedProjects.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-base-content/70">آرشیو برنامه‌های قبلی</h2>
            <span className="badge badge-ghost badge-sm">فقط خواندنی — غیرقابل تغییر</span>
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {archivedProjects.map((project) => (
              <ProjectCard
                key={project.id}
                project={project}
                term={termById.get(project.term_id)}
                facultyName={project.faculty_id ? facultyById.get(project.faculty_id)?.name : undefined}
                planner={planner}
                activating={activate.isPending}
                onActivate={() => activate.mutate(project.id)}
              />
            ))}
          </div>
        </div>
      )}

      {projects.isSuccess && rows.length === 0 && (
        <div className="card bg-base-100 shadow p-10 text-center text-base-content/60">
          {planner
            ? "هنوز پروژه‌ای ساخته نشده است. ابتدا یک نیمسال ثبت کنید، سپس پروژه بسازید."
            : "هنوز ترمی برای مشاهده در دسترس نیست."}
        </div>
      )}
    </section>
  );
}

function ProjectCard({
  project,
  term,
  facultyName,
  planner,
  activating,
  onActivate
}: {
  project: Project;
  term?: Term;
  facultyName?: string;
  planner: boolean;
  activating: boolean;
  onActivate: () => void;
}) {
  const latest = useQuery({
    queryKey: ["latestRun", project.id],
    queryFn: () => api.latestRun(project.id)
  });
  const metrics = latest.data?.metrics;
  const ready = Boolean(latest.data);
  const complete = metrics ? metrics.scheduled_sessions >= metrics.total_sessions && metrics.total_sessions > 0 : false;
  const archived = !project.is_active;

  return (
    <div
      className={`card bg-base-100 shadow transition hover:shadow-lg ${
        archived ? "border border-base-300 opacity-85" : "border-2 border-success/60"
      }`}
    >
      <div className="card-body p-5 gap-3">
        <div className="flex items-start justify-between gap-2">
          <div className="space-y-1">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className={`badge badge-xs font-semibold ${archived ? "badge-ghost" : "badge-success"}`}>
                {archived ? "آرشیو (غیرقابل تغییر)" : "فعال"}
              </span>
              <span className="badge badge-outline badge-xs font-semibold tabular-nums">
                {term ? fa(term.code) : fa(project.term_id)}
              </span>
              {term?.semester_label && (
                <span className="badge badge-info badge-soft badge-xs">{term.semester_label}</span>
              )}
            </div>
            <h2 className="font-bold text-base leading-snug">{project.name}</h2>
          </div>
          {facultyName && (
            <span className="badge badge-primary badge-outline badge-sm whitespace-nowrap shrink-0">
              {facultyName}
            </span>
          )}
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
          <Link className={`btn btn-sm ${archived ? "btn-outline" : "btn-primary"}`} to={`/projects/${project.id}`}>
            {archived ? "مشاهده آرشیو" : "ورود به فضای کار"}
          </Link>
          {!archived && (
            <Link className="btn btn-sm btn-ghost" to={`/projects/${project.id}/setup`}>پیش‌نیازها</Link>
          )}
          {planner && archived && (
            <button
              type="button"
              className="btn btn-sm btn-ghost text-primary ms-auto"
              disabled={activating}
              onClick={onActivate}
            >
              فعال‌سازی
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
