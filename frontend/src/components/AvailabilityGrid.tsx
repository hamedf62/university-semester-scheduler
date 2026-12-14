import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { AvailabilityWindow, TimeSlot } from "../lib/api";
import { fa } from "../lib/format";

const DAY_LABELS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];

interface Props {
  slots: TimeSlot[];
  windows: AvailabilityWindow[];
  onChange: (windows: AvailabilityWindow[]) => void;
  days?: number[];
}

function toMatrix(windows: AvailabilityWindow[]): Set<string> {
  const set = new Set<string>();
  for (const w of windows) {
    for (let o = w.start_ordinal; o <= w.end_ordinal; o += 1) set.add(`${w.day_of_week}-${o}`);
  }
  return set;
}

/** امضای پایدار از چند پنجره، برای مقایسه بدون حساسیت به ترتیب. */
function signature(windows: AvailabilityWindow[]): string {
  return windows
    .map((w) => `${w.day_of_week}:${w.start_ordinal}-${w.end_ordinal}`)
    .sort()
    .join(",");
}

function matrixToWindows(set: Set<string>, days: number[], ordinals: number[]): AvailabilityWindow[] {
  const out: AvailabilityWindow[] = [];
  for (const day of days) {
    let start: number | null = null;
    for (let i = 0; i < ordinals.length; i += 1) {
      const filled = set.has(`${day}-${ordinals[i]}`);
      if (filled && start === null) start = ordinals[i];
      if ((!filled || i === ordinals.length - 1) && start !== null) {
        const end = filled && i === ordinals.length - 1 ? ordinals[i] : ordinals[i - 1];
        out.push({ day_of_week: day, start_ordinal: start, end_ordinal: end });
        start = null;
      }
    }
  }
  return out;
}

/** شبکهٔ رنگ‌آمیزی با کشیدن ماوس. هر تغییر فوراً به والد می‌رود. */
export function AvailabilityGrid({ slots, windows, onChange, days = [0, 1, 2, 3, 4, 5] }: Props) {
  const ordinals = useMemo(
    () => [...new Set(slots.map((s) => s.ordinal))].sort((a, b) => a - b),
    [slots]
  );
  const labels = useMemo(() => {
    const map = new Map<string, string>();
    for (const slot of slots) map.set(`${slot.day_of_week}-${slot.ordinal}`, `${slot.start_time}–${slot.end_time}`);
    return map;
  }, [slots]);

  const [filled, setFilled] = useState(() => toMatrix(windows));
  const dragging = useRef(false);
  const mode = useRef<"add" | "remove">("add");
  // امضای آخرین وضعیتی که خودمان به والد فرستادیم؛ تا بازگشت همان مقدار
  // باعث بازنویسی شبکه نشود.
  const lastEmitted = useRef(signature(windows));

  // وقتی والد پنجره‌ها را از بیرون عوض کند (بارگذاری استاد یا تبدیل متن)
  // شبکه باید همگام شود، وگرنه پنجره‌های ذخیره‌شده هرگز دیده نمی‌شوند.
  useEffect(() => {
    const incoming = signature(windows);
    if (incoming === lastEmitted.current) return;
    lastEmitted.current = incoming;
    setFilled(toMatrix(windows));
  }, [windows]);

  const commit = useCallback(
    (next: Set<string>) => {
      setFilled(new Set(next));
      const produced = matrixToWindows(next, days, ordinals);
      lastEmitted.current = signature(produced);
      onChange(produced);
    },
    [days, ordinals, onChange]
  );

  const paint = useCallback(
    (day: number, ordinal: number) => {
      const key = `${day}-${ordinal}`;
      const next = new Set(filled);
      if (mode.current === "add") next.add(key);
      else next.delete(key);
      commit(next);
    },
    [filled, commit]
  );

  const startPaint = (day: number, ordinal: number) => {
    dragging.current = true;
    mode.current = filled.has(`${day}-${ordinal}`) ? "remove" : "add";
    paint(day, ordinal);
  };

  const applyPreset = (preset: "all" | "morning" | "evening" | "sat-tue" | "clear") => {
    const next = new Set<string>();
    if (preset !== "clear") {
      for (const day of days) {
        if (preset === "sat-tue" && day > 3) continue;
        for (const ordinal of ordinals) {
          const morning = ordinal <= 1;
          const evening = ordinal >= 4;
          if (
            preset === "all" ||
            preset === "sat-tue" ||
            (preset === "morning" && morning) ||
            (preset === "evening" && evening)
          ) {
            next.add(`${day}-${ordinal}`);
          }
        }
      }
    }
    commit(next);
  };

  const toggleDay = (day: number) => {
    const allSelected = ordinals.every((o) => filled.has(`${day}-${o}`));
    const next = new Set(filled);
    for (const o of ordinals) {
      if (allSelected) next.delete(`${day}-${o}`);
      else next.add(`${day}-${o}`);
    }
    commit(next);
  };

  const selectedCount = filled.size;

  return (
    <div
      className="space-y-3 select-none"
      onMouseLeave={() => { dragging.current = false; }}
      onMouseUp={() => { dragging.current = false; }}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          <button type="button" className="btn btn-xs btn-outline" onClick={() => applyPreset("all")}>همه روزها ۸–۲۰</button>
          <button type="button" className="btn btn-xs btn-outline" onClick={() => applyPreset("sat-tue")}>روزهای شنبه تا سه‌شنبه</button>
          <button type="button" className="btn btn-xs btn-outline" onClick={() => applyPreset("morning")}>فقط صبح‌ها</button>
          <button type="button" className="btn btn-xs btn-outline" onClick={() => applyPreset("evening")}>فقط عصرها</button>
          <button type="button" className="btn btn-xs btn-ghost text-error" onClick={() => applyPreset("clear")}>پاک کردن</button>
        </div>
        <div className="badge badge-success badge-outline gap-1 text-xs">
          <span>{fa(selectedCount)} بازه انتخاب‌شده</span>
          <span>({fa(selectedCount * 2)} ساعت)</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="table table-sm table-fixed">
          <thead>
            <tr>
              <th className="w-28">بازه</th>
              {days.map((day) => (
                <th key={day} className="text-center text-xs p-1">
                  <button
                    type="button"
                    aria-label={`انتخاب کل روز ${DAY_LABELS[day]}`}
                    className="btn btn-xs btn-ghost w-full font-bold"
                    title={`انتخاب یا حذف کل روز ${DAY_LABELS[day]}`}
                    onClick={() => toggleDay(day)}
                  >
                    {DAY_LABELS[day]}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ordinals.map((ordinal) => (
              <tr key={ordinal}>
                <th className="text-xs font-normal whitespace-nowrap">
                  {labels.get(`${days[0]}-${ordinal}`) ?? `بازه ${ordinal + 1}`}
                </th>
                {days.map((day) => {
                  const active = filled.has(`${day}-${ordinal}`);
                  return (
                    <td key={day} className="p-1">
                      <button
                        type="button"
                        data-day={day}
                        data-ordinal={ordinal}
                        aria-label={`${DAY_LABELS[day]} ${labels.get(`${day}-${ordinal}`) ?? ordinal}`}
                        aria-pressed={active}
                        onMouseDown={(e) => {
                          e.preventDefault();
                          startPaint(day, ordinal);
                        }}
                        onMouseEnter={() => { if (dragging.current) paint(day, ordinal); }}
                        onMouseUp={() => { dragging.current = false; }}
                        onTouchStart={(e) => {
                          e.preventDefault();
                          startPaint(day, ordinal);
                        }}
                        onTouchMove={(e) => {
                          if (!dragging.current) return;
                          const touch = e.touches[0];
                          if (!touch) return;
                          const el = document.elementFromPoint(touch.clientX, touch.clientY) as HTMLElement | null;
                          const d = el?.dataset?.day;
                          const o = el?.dataset?.ordinal;
                          if (d !== undefined && o !== undefined) paint(Number(d), Number(o));
                        }}
                        onTouchEnd={() => { dragging.current = false; }}
                        onKeyDown={(event) => {
                          if (event.key === " " || event.key === "Enter") {
                            event.preventDefault();
                            mode.current = active ? "remove" : "add";
                            paint(day, ordinal);
                          }
                        }}
                        className={`h-9 w-full rounded-lg transition-colors cursor-pointer touch-none ${
                          active ? "bg-success text-success-content hover:bg-success/80 shadow-xs" : "bg-base-200 hover:bg-base-300"
                        }`}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-base-content/60">
        با کشیدن ماوس یا لمس رنگ کنید؛ روی نام هر روز کلیک کنید تا کل آن روز انتخاب یا پاک شود.
      </p>
    </div>
  );
}
