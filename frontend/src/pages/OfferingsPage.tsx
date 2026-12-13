import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { ProjectPicker } from "../components/ProjectPicker";

/** انتخاب دروس قابل ارائهٔ ترم؛ فقط دروس رشته‌های مجاز کاربر نمایش داده می‌شود. */
export function OfferingsPage() {
  const queryClient = useQueryClient();
  const [projectId, setProjectId] = useState<number | null>(null);
  const [programId, setProgramId] = useState<number | null>(null);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [message, setMessage] = useState<string | null>(null);

  const offerings = useQuery({
    queryKey: ["offerings", projectId],
    queryFn: () => api.offerings(projectId!),
    enabled: projectId !== null
  });

  useEffect(() => {
    if (offerings.data) {
      setPicked(new Set(offerings.data.filter((o) => o.selected).map((o) => o.course_id)));
    }
  }, [offerings.data]);

  const programs = useMemo(() => {
    const map = new Map<number, string>();
    offerings.data?.forEach((o) => map.set(o.program_id, o.program));
    return [...map.entries()];
  }, [offerings.data]);

  const rows = (offerings.data ?? []).filter((o) => programId === null || o.program_id === programId);
  const bySemester = useMemo(() => {
    const groups = new Map<number, typeof rows>();
    rows.forEach((o) => groups.set(o.semester_no, [...(groups.get(o.semester_no) ?? []), o]));
    return [...groups.entries()].sort((a, b) => a[0] - b[0]);
  }, [rows]);

  const save = useMutation({
    mutationFn: () => api.setOfferings(projectId!, [...picked]),
    onSuccess: async (r) => {
      setMessage(`${r.count} درس برای این ترم ذخیره شد.`);
      await queryClient.invalidateQueries({ queryKey: ["offerings", projectId] });
    },
    onError: (e: Error) => setMessage(`خطا: ${e.message}`)
  });

  const toggle = (id: number) =>
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  const setMany = (ids: number[], on: boolean) =>
    setPicked((prev) => {
      const next = new Set(prev);
      ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
      return next;
    });

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <h1 className="text-2xl font-bold">دروس قابل ارائه در ترم</h1>
        <ProjectPicker value={projectId} onChange={setProjectId} />
        {programs.length > 1 && (
          <select className="select select-bordered select-sm" value={programId ?? ""}
            onChange={(e) => setProgramId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">همهٔ رشته‌های من</option>
            {programs.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        )}
        <div className="flex-1" />
        <span className="badge badge-lg">{picked.size} درس انتخاب‌شده</span>
        <button className="btn btn-primary btn-sm" disabled={save.isPending || projectId === null}
          onClick={() => save.mutate()}>ذخیره</button>
      </div>
      {message && <div className="alert alert-info py-2">{message}</div>}
      {offerings.isError && <div className="alert alert-error">{(offerings.error as Error).message}</div>}
      {!offerings.isLoading && rows.length === 0 && (
        <div className="alert">درسی در رشته‌های شما تعریف نشده است. با مدیر سامانه تماس بگیرید.</div>
      )}
      {bySemester.map(([semester, items]) => (
        <div key={semester} className="card bg-base-100 shadow">
          <div className="card-body p-4">
            <div className="flex items-center gap-3">
              <h2 className="font-bold">نیمسال {semester} برنامه</h2>
              <button className="btn btn-xs" onClick={() => setMany(items.map((i) => i.course_id), true)}>انتخاب همه</button>
              <button className="btn btn-xs btn-ghost" onClick={() => setMany(items.map((i) => i.course_id), false)}>حذف همه</button>
            </div>
            <div className="grid gap-1 md:grid-cols-2">
              {items.map((o) => (
                <label key={`${o.program_id}-${o.course_id}`} className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" className="checkbox checkbox-sm checkbox-primary"
                    checked={picked.has(o.course_id)} onChange={() => toggle(o.course_id)} />
                  <span>{o.name}</span>
                  <span className="text-xs opacity-60">{o.code} · {o.units} واحد · {o.program}</span>
                  {!o.is_required && <span className="badge badge-ghost badge-sm">اختیاری</span>}
                </label>
              ))}
            </div>
          </div>
        </div>
      ))}
    </section>
  );
}
