import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AdminUser, type AdminUserInput, type Program, type Teacher } from "../lib/api";
import { ROLE_LABELS } from "../lib/roles";

const empty: AdminUserInput = {
  username: "", password: "", display_name: "", role: "department_expert", teacher_id: null, program_ids: []
};

/** پنل مدیریت کاربران (فقط مدیر سامانه). */
export function AdminUsersPage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<AdminUserInput>(empty);
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const [error, setError] = useState<string | null>(null);

  const users = useQuery({ queryKey: ["admin-users"], queryFn: api.adminUsers });
  const programs = useQuery({ queryKey: ["programs"], queryFn: () => api.listAll<Program>("programs") });
  const teachers = useQuery({ queryKey: ["teachers"], queryFn: () => api.listAll<Teacher>("teachers") });

  const programNameMap = useMemo(() => {
    const map = new Map<number, string>();
    for (const p of programs.data?.items ?? []) map.set(p.id, p.name);
    return map;
  }, [programs.data]);

  const done = async () => {
    setForm(empty); setEditing(null); setError(null);
    await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
  };
  const save = useMutation({
    mutationFn: () => {
      if (editing) {
        const { username: _u, ...rest } = form;
        return api.updateAdminUser(editing.id, { ...rest, password: form.password || undefined });
      }
      return api.createAdminUser(form);
    },
    onSuccess: done,
    onError: (e: Error) => setError(e.message)
  });
  const toggleActive = useMutation({
    mutationFn: (u: AdminUser) => api.updateAdminUser(u.id, { is_active: !u.is_active }),
    onSuccess: done,
    onError: (e: Error) => setError(e.message)
  });

  const edit = (u: AdminUser) => {
    setEditing(u);
    setForm({ username: u.username, password: "", display_name: u.display_name, role: u.role,
      teacher_id: u.teacher_id, program_ids: u.program_ids });
  };
  const needsPrograms = form.role === "department_head" || form.role === "department_expert";
  const toggleProgram = (id: number) => {
    const current = new Set(form.program_ids ?? []);
    if (current.has(id)) current.delete(id); else current.add(id);
    setForm({ ...form, program_ids: [...current] });
  };

  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-bold">پنل مدیریت کاربران</h1>
      {error && <div className="alert alert-error py-2">{error}</div>}

      <form
        className="card bg-base-100 shadow p-5 grid gap-3 md:grid-cols-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <h2 className="md:col-span-3 font-bold">{editing ? `ویرایش «${editing.username}»` : "کاربر جدید"}</h2>
        <input className="input input-bordered" aria-label="نام کاربری" placeholder="نام کاربری" disabled={!!editing}
          value={form.username ?? ""} onChange={(e) => setForm({ ...form, username: e.target.value })} />
        <input className="input input-bordered" aria-label="رمز عبور" placeholder={editing ? "رمز جدید (اختیاری)" : "رمز عبور"} type="password"
          value={form.password ?? ""} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <input className="input input-bordered" aria-label="نام نمایشی" placeholder="نام نمایشی"
          value={form.display_name ?? ""} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
        <select className="select select-bordered" aria-label="نقش" value={form.role}
          onChange={(e) => setForm({ ...form, role: e.target.value })}>
          {Object.entries(ROLE_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select className="select select-bordered" aria-label="استاد متصل" value={form.teacher_id ?? ""}
          onChange={(e) => setForm({ ...form, teacher_id: e.target.value ? Number(e.target.value) : null })}>
          <option value="">بدون اتصال به استاد</option>
          {teachers.data?.items.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
        <div className="flex gap-2 items-center">
          <button type="submit" className="btn btn-primary" disabled={save.isPending}>
            {editing ? "ذخیره" : "افزودن"}
          </button>
          {editing && <button type="button" className="btn btn-ghost" onClick={() => { setEditing(null); setForm(empty); }}>انصراف</button>}
        </div>
        {needsPrograms && (
          <div className="md:col-span-3">
            <div className="text-sm mb-1">رشته‌های مجاز</div>
            <div className="flex flex-wrap gap-3">
              {programs.data?.items.map((p) => (
                <label key={p.id} className="flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" className="checkbox checkbox-sm"
                    checked={(form.program_ids ?? []).includes(p.id)} onChange={() => toggleProgram(p.id)} />
                  <span>{p.name}</span>
                </label>
              ))}
            </div>
          </div>
        )}
      </form>

      <div className="card bg-base-100 shadow overflow-x-auto">
        <table className="table">
          <thead><tr><th>نام کاربری</th><th>نام</th><th>نقش</th><th>استاد متصل</th><th>رشته‌ها</th><th>وضعیت</th><th /></tr></thead>
          <tbody>
            {users.isLoading && (
              <tr><td colSpan={7} className="py-8 text-center"><span className="loading loading-spinner loading-sm text-primary" /></td></tr>
            )}
            {users.data?.map((u) => (
              <tr key={u.id} className={u.is_active ? "" : "opacity-50"}>
                <td>{u.username}</td>
                <td>{u.display_name}</td>
                <td><span className="badge badge-outline">{ROLE_LABELS[u.role] ?? u.role}</span></td>
                <td>{u.teacher_name || "—"}</td>
                <td>{u.program_ids.map((id) => programNameMap.get(id)).filter(Boolean).join("، ") || "—"}</td>
                <td>{u.is_active ? "فعال" : "غیرفعال"}</td>
                <td className="flex gap-1">
                  <button className="btn btn-xs" onClick={() => edit(u)}>ویرایش</button>
                  <button className="btn btn-xs btn-ghost" onClick={() => toggleActive.mutate(u)}>
                    {u.is_active ? "غیرفعال‌سازی" : "فعال‌سازی"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
