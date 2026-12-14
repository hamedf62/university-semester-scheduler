import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type AvailabilityWindow } from "../lib/api";
import { DAYS, fa } from "../lib/format";

function toSet(windows: AvailabilityWindow[]): Set<string> {
  const set = new Set<string>();
  for (const w of windows) {
    for (let o = w.start_ordinal; o <= w.end_ordinal; o += 1) set.add(`${w.day_of_week}-${o}`);
  }
  return set;
}

function toWindows(set: Set<string>, days: number[], ordinals: number[]): AvailabilityWindow[] {
  const out: AvailabilityWindow[] = [];
  for (const day of days) {
    let start: number | null = null;
    ordinals.forEach((ordinal, i) => {
      const on = set.has(`${day}-${ordinal}`);
      if (on && start === null) start = ordinal;
      const last = i === ordinals.length - 1;
      if (start !== null && (!on || last)) {
        out.push({ day_of_week: day, start_ordinal: start, end_ordinal: on ? ordinal : ordinals[i - 1] });
        start = null;
      }
    });
  }
  return out;
}

/** برنامهٔ حضور هفتگی استاد: کارت هر روز، با انتخاب بازه‌های زمانی با یک لمس. ذخیرهٔ خودکار. */
export function WeeklyPlanner({ projectId, teacherId }: { projectId: number; teacherId: number }) {
  const slots = useQuery({ queryKey: ["timeslots"], queryFn: api.timeslots });
  const saved = useQuery({
    queryKey: ["availability", teacherId, projectId],
    queryFn: () => api.availability(teacherId, projectId)
  });
  const [filled, setFilled] = useState<Set<string>>(new Set());
  const [state, setState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [confirmClear, setConfirmClear] = useState(false);
  const timer = useRef<number | null>(null);
  const loaded = useRef(false);

  useEffect(() => {
    loaded.current = false;
    setFilled(new Set());
    setState("idle");
    setConfirmClear(false);
    if (timer.current) {
      window.clearTimeout(timer.current);
      timer.current = null;
    }
    return () => {
      if (timer.current) {
        window.clearTimeout(timer.current);
        timer.current = null;
      }
    };
  }, [teacherId, projectId]);
  useEffect(() => {
    if (saved.data && !loaded.current) {
      loaded.current = true;
      setFilled(toSet(saved.data));
    }
  }, [saved.data]);

  const { days, ordinals, label } = useMemo(() => {
    const list = slots.data ?? [];
    const labels = new Map<number, string>();
    for (const s of list) if (!labels.has(s.ordinal)) labels.set(s.ordinal, `${s.start_time}–${s.end_time}`);
    const dayList = [...new Set(list.map((s) => s.day_of_week))].sort((a, b) => a - b);
    return {
      days: dayList.length ? dayList : [0, 1, 2, 3, 4, 5],
      ordinals: [...labels.keys()].sort((a, b) => a - b),
      label: labels
    };
  }, [slots.data]);

  const save = useMutation({
    mutationFn: (payload: { tid: number; pid: number; windows: AvailabilityWindow[] }) =>
      api.setAvailability(payload.tid, payload.pid, payload.windows),
    onMutate: () => setState("saving"),
    onSuccess: () => setState("saved"),
    onError: () => setState("error")
  });

  const update = (next: Set<string>) => {
    setFilled(next);
    setConfirmClear(false);
    if (timer.current) window.clearTimeout(timer.current);
    const tid = teacherId;
    const pid = projectId;
    const windows = toWindows(next, days, ordinals);
    timer.current = window.setTimeout(() => save.mutate({ tid, pid, windows }), 400);
  };

  const toggle = (day: number, ordinal: number) => {
    const next = new Set(filled);
    const key = `${day}-${ordinal}`;
    if (next.has(key)) next.delete(key);
    else next.add(key);
    update(next);
  };
  const setDay = (day: number, on: boolean) => {
    const next = new Set(filled);
    for (const o of ordinals) {
      if (on) next.add(`${day}-${o}`);
      else next.delete(`${day}-${o}`);
    }
    update(next);
  };
  const dayCount = (day: number) => ordinals.filter((o) => filled.has(`${day}-${o}`)).length;
  const activeDays = days.filter((d) => dayCount(d) > 0).length;
  const totalSlots = days.reduce((sum, d) => sum + dayCount(d), 0);

  if (slots.isLoading || saved.isLoading) return <p className="text-base-content/60">در حال بارگذاری…</p>;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-base-100 p-4 shadow">
        <div
          className="radial-progress text-primary"
          style={{ "--value": Math.round((activeDays / days.length) * 100), "--size": "3.5rem" } as React.CSSProperties}
          role="progressbar"
          aria-valuenow={activeDays}
          aria-valuemin={0}
          aria-valuemax={days.length}
          aria-label="تعداد روزهای حضور"
        >
          <span className="text-sm font-bold">{fa(activeDays)}/{fa(days.length)}</span>
        </div>
        <div className="flex-1 min-w-[12rem]">
          <div className="font-bold">{activeDays ? `در ${fa(activeDays)} روز هفته حضور دارید` : "هنوز روزی انتخاب نکرده‌اید"}</div>
          <div className="text-xs text-base-content/60">{fa(totalSlots)} بازهٔ دوساعته در هفته</div>
        </div>
        <span className={`badge ${state === "error" ? "badge-error" : state === "saved" ? "badge-success" : "badge-ghost"}`}>
          {state === "saving" ? "در حال ذخیره…" : state === "saved" ? "✓ ذخیره شد" : state === "error" ? "خطا در ذخیره" : "ذخیرهٔ خودکار"}
        </span>
        {totalSlots > 0 && (
          confirmClear ? (
            <div className="flex items-center gap-1">
              <button className="btn btn-xs btn-error" onClick={() => update(new Set())}>تأیید پاک‌کردن</button>
              <button className="btn btn-xs btn-ghost" onClick={() => setConfirmClear(false)}>انصراف</button>
            </div>
          ) : (
            <button className="btn btn-sm btn-ghost" onClick={() => setConfirmClear(true)}>پاک‌کردن همه</button>
          )
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {days.map((day) => {
          const count = dayCount(day);
          const full = count === ordinals.length;
          return (
            <div key={day} className={`rounded-2xl border-2 p-4 transition ${count ? "border-primary/40 bg-primary/5" : "border-base-300 bg-base-100"}`}>
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <div className="text-lg font-bold">{DAYS[day]}</div>
                  <div className="text-xs text-base-content/60">{count ? `${fa(count)} بازه انتخاب شده` : "حضور ندارم"}</div>
                </div>
                <label className="flex cursor-pointer items-center gap-2 text-xs">
                  تمام روز
                  <input type="checkbox" className="toggle toggle-primary toggle-sm" checked={full} onChange={(e) => setDay(day, e.target.checked)} />
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {ordinals.map((o) => {
                  const on = filled.has(`${day}-${o}`);
                  return (
                    <button
                      key={o}
                      type="button"
                      aria-pressed={on}
                      onClick={() => toggle(day, o)}
                      className={`btn btn-sm h-10 ${on ? "btn-primary" : "btn-outline border-base-300 text-base-content/70"}`}
                    >
                      {fa(label.get(o) ?? o)}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
