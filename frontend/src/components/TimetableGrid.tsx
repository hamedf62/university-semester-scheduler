import { useEffect, useMemo, useState } from "react";
import type { ScheduleRow } from "../lib/api";
import {
  DAYS, ORDINALS, colorFor, dayName, fa, fold, slotLabel, weekLabel
} from "../lib/format";

export interface TimetableRow extends ScheduleRow {
  department?: string;
  course_id?: number;
  section_id?: number;
  notes?: string;
}

type WeekFilter = "all" | "odd" | "even";

interface Props {
  rows: TimetableRow[];
  /** اگر true، نمای تجمیعی آغازین با شمارش جلسات هر خانه. */
  overviewByDefault?: boolean;
  height?: string;
}

/**
 * شبکه هفتگی. سه حالت دارد و خودش تشخیص می‌دهد:
 *  - تجمیعی: خانه‌ها شمارش و ترکیب گروه‌های آموزشی را نشان می‌دهند
 *    (۱۴۰۳ جلسه در یک شبکهٔ ۶×۶ قابل خواندن نیست).
 *  - جزئی: با انتخاب گروه آموزشی/استاد/کلاس یا جستجو، کارت هر جلسه دیده می‌شود.
 *  - انتخاب خانه: کلیک روی خانهٔ تجمیعی، فهرست همان خانه را باز می‌کند.
 */
export function TimetableGrid({ rows, overviewByDefault = true, height = "auto" }: Props) {
  const [department, setDepartment] = useState("");
  const [teacher, setTeacher] = useState("");
  const [room, setRoom] = useState("");
  const [week, setWeek] = useState<WeekFilter>("all");
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const [detail, setDetail] = useState<TimetableRow | null>(null);
  const [forceOverview, setForceOverview] = useState<boolean | null>(null);

  const departments = useMemo(() => {
    const counts = new Map<string, number>();
    for (const row of rows) {
      const key = row.department || "بدون گروه";
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [rows]);

  const teachers = useMemo(() => {
    const names = new Set<string>();
    for (const row of rows) if (row.teacher_name) names.add(row.teacher_name);
    return [...names].sort((a, b) => a.localeCompare(b, "fa"));
  }, [rows]);

  const rooms = useMemo(() => {
    const names = new Set<string>();
    for (const row of rows) if (row.room_name) names.add(row.room_name);
    return [...names].sort((a, b) => a.localeCompare(b, "fa"));
  }, [rows]);

  const needle = fold(query);
  const focused = Boolean(department || teacher || room || needle);

  useEffect(() => {
    if (!detail) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDetail(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [detail]);

  const filtered = useMemo(() => {
    const matchesWeek = (row: TimetableRow) => {
      if (week === "all") return true;
      const target = week === "odd" ? 0 : 1;
      return (row.weeks ?? []).includes(target);
    };
    return rows.filter((row) => {
      if (department && (row.department || "بدون گروه") !== department) return false;
      if (teacher && row.teacher_name !== teacher) return false;
      if (room && row.room_name !== room) return false;
      if (!matchesWeek(row)) return false;
      if (needle) {
        const haystack = fold(
          [
            row.course_name, row.course_code, row.teacher_name, row.room_name,
            row.group_names, row.section_code
          ].join(" ")
        );
        if (!haystack.includes(needle)) return false;
      }
      return true;
    });
  }, [rows, department, teacher, room, week, needle]);

  const overview = forceOverview ?? (overviewByDefault ? !focused : false);

  const cells = useMemo(() => {
    const map = new Map<string, TimetableRow[]>();
    for (const row of filtered) {
      const key = `${row.day}-${row.ordinal}`;
      const bucket = map.get(key);
      if (bucket) bucket.push(row);
      else map.set(key, [row]);
    }
    for (const bucket of map.values()) {
      bucket.sort((a, b) => a.course_name.localeCompare(b.course_name, "fa"));
    }
    return map;
  }, [filtered]);

  const cellTopDepts = useMemo(() => {
    const map = new Map<string, [string, number][]>();
    for (const [key, items] of cells.entries()) {
      map.set(key, topDepartments(items));
    }
    return map;
  }, [cells]);

  const pickedRows = picked ? cells.get(picked) ?? [] : [];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="form-control">
          <span className="label-text text-xs mb-1">گروه آموزشی</span>
          <select
            className="select select-bordered select-sm w-48"
            value={department}
            onChange={(event) => { setDepartment(event.target.value); setPicked(null); setForceOverview(null); }}
          >
            <option value="">همه ({fa(rows.length)} جلسه)</option>
            {departments.map(([name, count]) => (
              <option key={name} value={name}>{name} ({fa(count)})</option>
            ))}
          </select>
        </label>

        <label className="form-control">
          <span className="label-text text-xs mb-1">استاد</span>
          <select
            className="select select-bordered select-sm w-44"
            value={teacher}
            onChange={(event) => { setTeacher(event.target.value); setPicked(null); setForceOverview(null); }}
          >
            <option value="">همه</option>
            {teachers.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </label>

        <label className="form-control">
          <span className="label-text text-xs mb-1">کلاس</span>
          <select
            className="select select-bordered select-sm w-40"
            value={room}
            onChange={(event) => { setRoom(event.target.value); setPicked(null); setForceOverview(null); }}
          >
            <option value="">همه</option>
            {rooms.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </label>

        <label className="form-control">
          <span className="label-text text-xs mb-1">هفته</span>
          <select
            className="select select-bordered select-sm w-28"
            value={week}
            onChange={(event) => setWeek(event.target.value as WeekFilter)}
          >
            <option value="all">هر دو</option>
            <option value="odd">فرد</option>
            <option value="even">زوج</option>
          </select>
        </label>

        <label className="form-control flex-1 min-w-40">
          <span className="label-text text-xs mb-1">جستجو</span>
          <input
            className="input input-bordered input-sm w-full"
            placeholder="نام درس، استاد، کلاس…"
            value={query}
            onChange={(event) => { setQuery(event.target.value); setPicked(null); setForceOverview(null); }}
          />
        </label>

        <button
          className="btn btn-sm btn-ghost"
          onClick={() => {
            setDepartment(""); setTeacher(""); setRoom(""); setQuery(""); setWeek("all");
            setPicked(null); setForceOverview(null);
          }}
        >
          پاک‌کردن
        </button>

        <div role="tablist" className="tabs tabs-boxed tabs-sm">
          <button
            role="tab"
            className={`tab ${overview ? "tab-active" : ""}`}
            onClick={() => setForceOverview(true)}
            title="شمارش جلسات در هر خانه"
          >
            تجمیعی
          </button>
          <button
            role="tab"
            className={`tab ${!overview ? "tab-active" : ""}`}
            onClick={() => setForceOverview(false)}
            title="کارت هر جلسه با جزئیات"
          >
            جزئی
          </button>
        </div>
      </div>

      <div className="flex items-center gap-2 flex-wrap text-xs text-base-content/60">
        <span>
          {fa(filtered.length)} جلسه
          {filtered.length !== rows.length ? ` از ${fa(rows.length)}` : ""}
        </span>
        {department && <span className="badge badge-sm badge-outline">{department}</span>}
        {teacher && <span className="badge badge-sm badge-outline">{teacher}</span>}
        {room && <span className="badge badge-sm badge-outline">{room}</span>}
        {overview && filtered.length > 200 && (
          <span className="text-warning">برای دیدن جزئیات، گروه آموزشی یا استاد را انتخاب کنید.</span>
        )}
      </div>

      <div className="overflow-x-auto rounded-box border border-base-300 bg-base-100" style={{ maxHeight: height }}>
        <table className="table table-xs table-fixed w-full">
          <thead className="sticky top-0 z-10 bg-base-200">
            <tr>
              <th className="w-16 text-center">ساعت</th>
              {DAYS.slice(0, 6).map((day) => (
                <th key={day} className="text-center text-xs">{day}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ORDINALS.map((ordinal) => (
              <tr key={ordinal}>
                <th className="text-center align-middle bg-base-200/60">
                  <div className="text-[11px] font-bold">{slotLabel(ordinal)}</div>
                </th>
                {DAYS.slice(0, 6).map((_, day) => {
                  const key = `${day}-${ordinal}`;
                  const items = cells.get(key) ?? [];
                  const isNoon = ordinal === 2;
                  const isPicked = picked === key;
                  return (
                    <td
                      key={key}
                      className={`align-top p-1 ${isNoon ? "bg-warning/10" : ""} ${isPicked ? "ring-2 ring-primary/60" : ""}`}
                      onClick={(event) => {
                        if (event.target === event.currentTarget && items.length > 0) setPicked(key);
                      }}
                    >
                      {overview ? (
                        items.length === 0
                          ? <div className="h-6" />
                          : (
                            <button
                              className="w-full rounded-lg border border-base-300 bg-base-100/70 p-1.5 text-right hover:border-primary hover:bg-primary/5 transition"
                              onClick={() => setPicked(key)}
                            >
                              <div className="flex items-center justify-between">
                                <span className="badge badge-sm badge-ghost font-bold">{fa(items.length)}</span>
                                <span className="text-[10px] text-base-content/50">{dayName(day)}</span>
                              </div>
                              <div className="mt-1 flex flex-wrap gap-0.5">
                                {(cellTopDepts.get(key) ?? []).map(([name, count]) => (
                                  <span
                                    key={name}
                                    className="rounded px-1 text-[10px] text-white/95"
                                    style={{ backgroundColor: colorFor(name) }}
                                    title={`${name}: ${count}`}
                                  >
                                    {name} {fa(count)}
                                  </span>
                                ))}
                              </div>
                            </button>
                          )
                      ) : (
                        <div className="space-y-1">
                          {items.map((row, index) => {
                            const color = colorFor(row.department || "بدون گروه");
                            return (
                              <button
                                key={`${row.course_code}-${row.section_code}-${index}`}
                                className="w-full rounded-md border-r-4 bg-base-100 p-1.5 text-right text-[11px] leading-tight shadow-sm transition hover:shadow-md hover:-translate-y-px"
                                style={{ borderRightColor: color, backgroundColor: `${color}14` }}
                                onClick={() => setDetail(row)}
                              >
                                <div className="font-bold truncate">{row.course_name}</div>
                                <div className="truncate text-base-content/70">{row.teacher_name || "بدون استاد"}</div>
                                <div className="flex items-center gap-1 text-[10px] text-base-content/55">
                                  <span className="truncate">{row.room_name}</span>
                                  <span>·</span>
                                  <span>{fa(row.population)} نفر</span>
                                </div>
                                {row.weeks?.length === 1 && (
                                  <div className="text-[10px] text-warning">{weekLabel(row.weeks)}</div>
                                )}
                              </button>
                            );
                          })}
                          {items.length === 0 && <div className="h-6" />}
                        </div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {picked && (
        <div className="card bg-base-100 shadow p-4 space-y-2">
          <div className="flex items-center gap-2">
            <h3 className="font-bold">
              جلسات {dayName(Number(picked.split("-")[0]))} · {slotLabel(Number(picked.split("-")[1]))}
            </h3>
            <span className="badge">{fa(pickedRows.length)}</span>
            <button className="btn btn-xs btn-ghost mr-auto" onClick={() => setPicked(null)}>بستن</button>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {pickedRows.map((row, index) => (
              <button
                key={index}
                className="rounded-lg border border-base-300 p-2 text-right text-xs hover:border-primary"
                style={{ backgroundColor: `${colorFor(row.department || "بدون گروه")}12` }}
                onClick={() => setDetail(row)}
              >
                <div className="font-bold">{row.course_name}</div>
                <div className="text-base-content/70">{row.teacher_name || "—"}</div>
                <div className="text-base-content/55">
                  {row.room_name} · {fa(row.population)} نفر · {row.department || "بدون گروه"}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {detail && (
        <div className="modal modal-open" role="dialog" aria-modal="true" onClick={() => setDetail(null)}>
          <div className="modal-box max-w-lg" onClick={(event) => event.stopPropagation()}>
            <h3 className="text-lg font-bold">{detail.course_name}</h3>
            <p className="text-sm text-base-content/60">
              {detail.course_code} · بخش {detail.section_code} · {detail.department || "بدون گروه آموزشی"}
            </p>
            <div className="divider my-2" />
            <dl className="grid grid-cols-2 gap-2 text-sm">
              <Field label="استاد" value={detail.teacher_name || "—"} />
              <Field label="کلاس" value={`${detail.room_name} (${fa(detail.room_capacity)} نفر)`} />
              <Field label="روز" value={dayName(detail.day)} />
              <Field label="ساعت" value={`${slotLabel(detail.ordinal)} (${detail.start_time}–${detail.end_time})`} />
              <Field label="هفته" value={weekLabel(detail.weeks)} />
              <Field label="جمعیت" value={`${fa(detail.population)} نفر`} />
              <Field label="گروه دانشجویی" value={detail.group_names || "—"} />
              <Field label="جلسه" value={`${fa(detail.meeting_index + 1)}`} />
            </dl>
            {detail.notes && <p className="mt-3 rounded bg-base-200 p-2 text-xs">{detail.notes}</p>}
            <div className="modal-action">
              <button
                className="btn btn-sm"
                onClick={() => { setTeacher(detail.teacher_name); setForceOverview(false); setDetail(null); }}
              >
                نمایش برنامهٔ استاد
              </button>
              <button className="btn btn-sm btn-primary" onClick={() => setDetail(null)}>بستن</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-base-content/50">{label}</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  );
}

function topDepartments(rows: TimetableRow[], limit = 3): [string, number][] {
  const counts = new Map<string, number>();
  for (const row of rows) {
    const key = row.department || "بدون گروه";
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const sorted = [...counts.entries()].sort((a, b) => b[1] - a[1]);
  if (sorted.length <= limit) return sorted;
  const head = sorted.slice(0, limit - 1);
  const rest = sorted.slice(limit - 1).reduce((sum, [, count]) => sum + count, 0);
  return [...head, ["سایر", rest]];
}