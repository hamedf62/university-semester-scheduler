import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, type Project, type Term } from "../lib/api";

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [termId, setTermId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  // /projects فهرست ساده برمی‌گرداند، نه صفحه‌بندی‌شده
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const terms = useQuery({ queryKey: ["terms"], queryFn: api.terms });

  const create = useMutation({
    mutationFn: () =>
      api.create<Project>("projects", { name, term_id: termId, description: "", is_active: true }),
    onSuccess: async () => {
      setName("");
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
  const termById = new Map<number, Term>((terms.data ?? []).map((t) => [t.id, t]));

  return (
    <section className="space-y-6">
      <div className="flex items-end justify-between flex-wrap gap-4">
        <h1 className="text-2xl font-bold">پروژه‌های برنامه‌ریزی</h1>
        <div className="flex gap-2 items-end">
          <label className="form-control w-56">
            <span className="label-text mb-1">نام پروژه</span>
            <input className="input input-bordered input-sm" value={name}
                   onChange={(e) => setName(e.target.value)} placeholder="برنامه نیمسال ۱۴۰۴-۱" />
          </label>
          <label className="form-control w-56">
            <span className="label-text mb-1">نیمسال</span>
            <select className="select select-bordered select-sm" value={termId ?? ""}
                    onChange={(e) => setTermId(e.target.value ? Number(e.target.value) : null)}>
              <option value="">انتخاب کنید</option>
              {(terms.data ?? []).map((term) => (
                <option key={term.id} value={term.id}>{term.code}</option>
              ))}
            </select>
          </label>
          <button className="btn btn-primary btn-sm" onClick={submit} disabled={create.isPending}>
            ایجاد
          </button>
        </div>
      </div>

      {error && <p className="text-error">{error}</p>}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {rows.map((project) => (
          <div key={project.id} className="card bg-base-100 shadow p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-bold">{project.name}</h2>
              <span className="badge badge-outline">
                {termById.get(project.term_id)?.code ?? project.term_id}
              </span>
            </div>
            <p className="text-sm text-base-content/60 min-h-5">{project.description || "—"}</p>
            <div className="flex gap-2 flex-wrap">
              <Link className="btn btn-sm btn-primary" to={`/projects/${project.id}/setup`}>
                پیش‌نیازها
              </Link>
              <Link className="btn btn-sm btn-outline" to={`/projects/${project.id}`}>
                بخش‌ها و اجرا
              </Link>
            </div>
          </div>
        ))}
        {projects.isSuccess && rows.length === 0 && (
          <div className="col-span-full card bg-base-100 shadow p-10 text-center text-base-content/60">
            هنوز پروژه‌ای ساخته نشده است. ابتدا یک نیمسال ثبت کنید، سپس پروژه بسازید.
          </div>
        )}
      </div>
    </section>
  );
}
