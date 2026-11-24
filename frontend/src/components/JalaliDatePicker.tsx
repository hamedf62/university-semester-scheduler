import { useEffect, useMemo, useRef, useState } from "react";
import {
  MONTH_NAMES,
  WEEK_DAYS,
  addMonths,
  daysInMonth,
  normalizeJalali,
  toFaDigits,
  todayJalali,
  weekdayOf
} from "../lib/jalali";

interface Props {
  label: string;
  value: string | null;
  onChange: (value: string | null) => void;
  required?: boolean;
  error?: string;
}

/** تقویم شمسی سبک و بدون وابستگی؛ مقدار ورودی/خروجی رشتهٔ لاتین «YYYY/MM/DD»
 *  و نمایش با ارقام فارسی است. */
export function JalaliDatePicker({ label, value, onChange, required, error }: Props) {
  const normalized = normalizeJalali(value);
  const [open, setOpen] = useState(false);
  const [cursor, setCursor] = useState(() => {
    const base = normalized ?? todayJalali();
    const [jy, jm] = base.split("/").map(Number);
    return { jy, jm };
  });
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  useEffect(() => {
    if (!normalized) return;
    const [jy, jm] = normalized.split("/").map(Number);
    setCursor({ jy, jm });
  }, [normalized]);

  const cells = useMemo(() => {
    const first = weekdayOf(cursor.jy, cursor.jm, 1);
    const length = daysInMonth(cursor.jy, cursor.jm);
    const items: (number | null)[] = Array.from({ length: first }, () => null);
    for (let day = 1; day <= length; day += 1) items.push(day);
    while (items.length % 7 !== 0) items.push(null);
    return items;
  }, [cursor]);

  const today = todayJalali();
  const selectedDay = normalized && normalized.startsWith(`${cursor.jy}/${String(cursor.jm).padStart(2, "0")}`)
    ? Number(normalized.slice(-2))
    : null;

  const pick = (day: number) => {
    onChange(`${cursor.jy}/${String(cursor.jm).padStart(2, "0")}/${String(day).padStart(2, "0")}`);
    setOpen(false);
  };

  return (
    <div className="form-control w-full" ref={boxRef}>
      <span className="label-text mb-1">
        {label}
        {required && <span className="text-error"> *</span>}
      </span>
      <div className="relative">
        <input
          className={`input input-bordered w-full cursor-pointer ${error ? "input-error" : ""}`}
          value={normalized ? toFaDigits(normalized) : ""}
          placeholder="۱۴۰۵/۰۱/۰۱"
          readOnly
          onClick={() => setOpen((prev) => !prev)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              setOpen((prev) => !prev);
            }
          }}
          aria-label={label}
        />
        {normalized && (
          <button
            type="button"
            className="absolute left-2 top-2 text-xs text-base-content/50 hover:text-error"
            onClick={() => onChange(null)}
            aria-label="پاک کردن تاریخ"
          >
            ✕
          </button>
        )}
        {open && (
          <div className="absolute z-50 mt-1 w-72 rounded-xl border border-base-300 bg-base-100 p-3 shadow-xl">
            <div className="mb-2 flex items-center justify-between gap-1">
              <button type="button" className="btn btn-xs btn-ghost" onClick={() => setCursor(addMonths(cursor.jy, cursor.jm, -1))}>
                ›
              </button>
              <div className="flex items-center gap-1 text-sm font-semibold">
                <span>{MONTH_NAMES[cursor.jm - 1]}</span>
                <select
                  className="select select-xs select-ghost font-mono"
                  value={cursor.jy}
                  onChange={(event) => setCursor({ ...cursor, jy: Number(event.target.value) })}
                >
                  {Array.from({ length: 11 }, (_, index) => cursor.jy - 5 + index).map((year) => (
                    <option key={year} value={year}>{toFaDigits(year)}</option>
                  ))}
                </select>
              </div>
              <button type="button" className="btn btn-xs btn-ghost" onClick={() => setCursor(addMonths(cursor.jy, cursor.jm, 1))}>
                ‹
              </button>
            </div>
            <div className="grid grid-cols-7 gap-1 text-center text-[10px] text-base-content/50">
              {WEEK_DAYS.map((day) => (
                <span key={day}>{day.slice(0, 1)}</span>
              ))}
            </div>
            <div className="mt-1 grid grid-cols-7 gap-1 text-center text-sm">
              {cells.map((day, index) => {
                if (!day) return <span key={`empty-${index}`} />;
                const iso = `${cursor.jy}/${String(cursor.jm).padStart(2, "0")}/${String(day).padStart(2, "0")}`;
                const isSelected = selectedDay === day;
                const isToday = iso === today;
                return (
                  <button
                    type="button"
                    key={`day-${day}`}
                    onClick={() => pick(day)}
                    className={[
                      "rounded-lg py-1 transition-colors",
                      isSelected ? "bg-primary text-primary-content" : "hover:bg-base-200",
                      isToday && !isSelected ? "ring-1 ring-primary/50" : ""
                    ].join(" ")}
                  >
                    {toFaDigits(day)}
                  </button>
                );
              })}
            </div>
            <div className="mt-2 flex justify-between text-xs">
              <button type="button" className="link link-hover" onClick={() => onChange(today)}>امروز</button>
              <button type="button" className="link link-hover text-base-content/60" onClick={() => setOpen(false)}>بستن</button>
            </div>
          </div>
        )}
      </div>
      {error && <span className="text-error text-sm mt-1">{error}</span>}
    </div>
  );
}