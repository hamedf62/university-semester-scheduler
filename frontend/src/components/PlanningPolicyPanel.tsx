import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type PlanningPolicy } from "../lib/api";
import { GOAL_HINTS, GOAL_LABELS, fa } from "../lib/format";

export function PlanningPolicyPanel({ projectId }: { projectId: number }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["policy", projectId], queryFn: () => api.policy(projectId) });
  const [draft, set] = useState<PlanningPolicy | null>(null);
  const p = draft ?? q.data?.policy;
  const save = useMutation({
    mutationFn: (v: PlanningPolicy) => api.setPolicy(projectId, v),
    onSuccess: async () => {
      await Promise.all(
        ["policy", "precheck", "readiness"].map((k) => qc.invalidateQueries({ queryKey: [k, projectId] }))
      );
      set(null);
    }
  });

  if (!p || !q.data) {
    return (
      <div className="card bg-base-100 shadow">
        <div className="card-body p-4 text-sm text-base-content/70">
          {q.isError ? "خطا در دریافت سیاست بهینه‌سازی" : "در حال دریافت سیاست بهینه‌سازی…"}
        </div>
      </div>
    );
  }

  function move(index: number, delta: number) {
    if (!p) return;
    const goals = [...p.enabled_goals];
    [goals[index], goals[index + delta]] = [goals[index + delta], goals[index]];
    set({ ...p, enabled_goals: goals });
  }

  const disabledGoals = q.data.available_goals.filter((g) => !p.enabled_goals.includes(g));

  return (
    <section className="card bg-base-100 shadow">
      <div className="card-body p-4 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="font-bold text-base">سیاست بهینه‌سازی ترم</h2>
          <span className="text-xs text-base-content/60">برنامه‌ریزی آرمانی سلسله‌مراتبی</span>
        </div>

        <details className="collapse collapse-arrow bg-base-200/60 rounded-box">
          <summary className="collapse-title text-sm font-medium py-2 min-h-0">
            قیود قطعی و محل تنظیم ({fa(q.data.hard_constraints.length)})
          </summary>
          <div className="collapse-content">
            <ul className="text-xs space-y-1 pt-1 list-disc pr-5 text-base-content/80">
              {q.data.hard_constraints.map((c) => (
                <li key={c.code}>
                  <span className="font-medium">{c.label}</span> — {c.source}
                </li>
              ))}
            </ul>
          </div>
        </details>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 items-center">
          <label className="form-control w-full">
            <span className="label-text text-xs mb-1">سقف جلسات روزانهٔ بخش</span>
            <input
              type="number"
              className="input input-bordered input-sm w-28"
              min={1}
              max={6}
              value={p.max_sessions_per_day_per_section}
              onChange={(e) => set({ ...p, max_sessions_per_day_per_section: Number(e.target.value) })}
            />
          </label>

          <label className="form-control w-full">
            <span className="label-text text-xs mb-1">سقف جمعیت دروس رشته (نفر)</span>
            <input
              type="number"
              className="input input-bordered input-sm w-28"
              min={1}
              max={500}
              value={p.max_section_population ?? 45}
              onChange={(e) => set({ ...p, max_section_population: Number(e.target.value) })}
            />
          </label>

          <label className="form-control w-full">
            <span className="label-text text-xs mb-1">سقف جمعیت دروس عمومی (نفر)</span>
            <input
              type="number"
              className="input input-bordered input-sm w-28"
              min={1}
              max={1000}
              value={p.max_general_section_population ?? 100}
              onChange={(e) => set({ ...p, max_general_section_population: Number(e.target.value) })}
            />
          </label>

          <label className="label cursor-pointer justify-start gap-2 pt-4">
            <input
              type="checkbox"
              className="checkbox checkbox-sm checkbox-primary"
              checked={p.minimize_room_waste}
              onChange={(e) => set({ ...p, minimize_room_waste: e.target.checked })}
            />
            <span className="label-text text-sm">کاهش صندلی خالی پس از تعیین زمان</span>
          </label>
        </div>

        <div className="space-y-2">
          <div className="text-xs font-medium text-base-content/70">ترتیب اولویت هدف‌ها (از بالا به پایین)</div>
          <ol className="space-y-1.5">
            {p.enabled_goals.map((g, i) => (
              <li
                key={g}
                className="flex items-center justify-between gap-2 bg-base-200/50 rounded-lg px-3 py-1.5 text-sm"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span className="badge badge-sm badge-neutral">{fa(i + 1)}</span>
                  <span className="font-medium truncate" title={GOAL_HINTS[g]}>
                    {GOAL_LABELS[g] ?? g}
                  </span>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    className="btn btn-xs btn-ghost"
                    disabled={i < 2}
                    onClick={() => move(i, -1)}
                  >
                    بالاتر
                  </button>
                  <button
                    type="button"
                    className="btn btn-xs btn-ghost"
                    disabled={!i || i === p.enabled_goals.length - 1}
                    onClick={() => move(i, 1)}
                  >
                    پایین‌تر
                  </button>
                  <button
                    type="button"
                    className="btn btn-xs btn-ghost text-error"
                    disabled={!i}
                    onClick={() => set({ ...p, enabled_goals: p.enabled_goals.filter((v) => v !== g) })}
                  >
                    غیرفعال
                  </button>
                </div>
              </li>
            ))}
          </ol>
        </div>

        {disabledGoals.length > 0 && (
          <div className="flex flex-wrap gap-1.5 items-center">
            <span className="text-xs text-base-content/60">هدف‌های غیرفعال:</span>
            {disabledGoals.map((g) => (
              <button
                type="button"
                key={g}
                className="btn btn-xs btn-outline"
                onClick={() => set({ ...p, enabled_goals: [...p.enabled_goals, g] })}
              >
                فعال‌سازی {GOAL_LABELS[g] ?? g}
              </button>
            ))}
          </div>
        )}

        <div className="flex items-center gap-3 pt-1">
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={
              !draft ||
              save.isPending ||
              p.max_sessions_per_day_per_section < 1 ||
              p.max_sessions_per_day_per_section > 6 ||
              (p.max_section_population ?? 45) < 1 ||
              (p.max_section_population ?? 45) > 500 ||
              (p.max_general_section_population ?? 100) < 1 ||
              (p.max_general_section_population ?? 100) > 1000
            }
            onClick={() => save.mutate(p)}
          >
            ذخیره سیاست
          </button>
          {save.isError && (
            <p role="alert" className="text-error text-xs">
              {save.error.message}
            </p>
          )}
          {save.isSuccess && !draft && (
            <p role="status" className="text-success text-xs">
              ذخیره شد.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
