import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, type Goal, type Metrics, type Report, type ScheduleRow } from "../lib/api";

const DAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];

//: نام فارسی اهداف؛ نمایش شناسهٔ انگلیسی به کاربر بی‌معناست.
const GOAL_LABELS: Record<string, string> = {
  unassigned: "جلسات بدون زمان",
  teacher_gap: "وقفهٔ بیکاری استاد",
  noon: "کلاس در ۱۲–۱۴",
  student_days: "روزهای حضور دانشجو",
  slot_preference: "تناسب ساعت با مقطع",
  student_gap: "وقفهٔ بیکاری دانشجو",
  teacher_days: "روزهای حضور استاد"
};

const STATUS_LABELS: Record<string, string> = {
  optimal: "بهینه",
  feasible: "شدنی",
  timeout: "زمان تمام شد",
  skipped: "اجرا نشد"
};
const ORDINALS = [0, 1, 2, 3, 4, 5];
type View = "grid" | "flat" | "teacher" | "group" | "room";

export function ReportPage() {
  const { runId, projectId } = useParams();
  const [view, setView] = useState<View>("grid");
  const [filter, setFilter] = useState("");

  const report = useQuery({ queryKey: ["report", runId], queryFn: () => api.report(runId!) });
  const goals = useQuery({ queryKey: ["goals", runId], queryFn: () => api.runGoals(runId!) });

  const cells = useMemo(() => {
    const map = new Map<string, ScheduleRow[]>();
    for (const row of report.data?.schedule ?? []) {
      const key = `${row.day}-${row.ordinal}`;
      map.set(key, [...(map.get(key) ?? []), row]);
    }
    return map;
  }, [report.data]);

  const filtered = useMemo(() => {
    const rows: ScheduleRow[] = report.data?.schedule ?? [];
    if (!filter.trim()) return rows;
    const needle = filter.trim();
    return rows.filter((row) =>
      [row.course_name, row.teacher_name, row.group_names, row.room_name, row.section_code]
        .join(" ").includes(needle)
    );
  }, [report.data, filter]);

  const metrics: Metrics | undefined = goals.data?.metrics;
  const goalRows: Goal[] = goals.data?.goals ?? [];

  return (
    <section className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold">فهرست جامع برنامه</h1>
          <p className="text-sm text-base-content/60">کد اجرا: <span className="font-mono">{runId?.slice(0, 8)}</span></p>
        </div>
        <div className="flex gap-2">
          <a className="btn btn-success btn-sm" href={api.exportUrl(runId!)}>خروجی Excel</a>
          <Link className="btn btn-sm btn-outline" to={`/projects/${projectId}`}>بازگشت به پروژه</Link>
        </div>
      </div>

      {metrics && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="جلسات زمان‌بندی‌شده" value={`${metrics.scheduled_sessions} / ${metrics.total_sessions}`} />
          <Stat label="بیکاری استاد" value={`${metrics.teacher_gap_hours} ساعت`} tone={metrics.teacher_gap_hours > 0 ? "warn" : "ok"} />
          <Stat label="روزهای حضور دانشجو" value={String(metrics.student_presence_days)} />
          <Stat label="بیکاری دانشجو" value={`${metrics.student_gap_hours} ساعت-نفر`} />
        </div>
      )}

      <div className="card bg-base-100 shadow p-4 space-y-3">
        <div className="flex items-center gap-3 flex-wrap">
          <h2 className="font-bold">دستیابی به اهداف</h2>
          <span className="text-xs text-base-content/50">به ترتیب اولویت</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {goalRows.map((goal, index) => (
            <span
              key={goal.name}
              title={STATUS_LABELS[goal.status] ?? goal.status}
              className={`badge badge-lg ${
                goal.value === null
                  ? "badge-ghost"
                  : goal.status === "optimal"
                    ? "badge-success"
                    : "badge-warning"
              }`}
            >
              {index + 1}. {GOAL_LABELS[goal.name] ?? goal.name} ={" "}
              {goal.value === null ? "—" : goal.value}
            </span>
          ))}
        </div>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <div role="tablist" className="tabs tabs-boxed">
          {(["grid", "flat", "teacher", "group", "room"] as View[]).map((key) => (
            <button key={key} role="tab" className={`tab ${view === key ? "tab-active" : ""}`}
                    onClick={() => setView(key)}>
              {{ grid: "شبکه هفتگی", flat: "فهرست کامل", teacher: "برنامه استاد",
                 group: "برنامه گروه", room: "برنامه کلاس" }[key]}
            </button>
          ))}
        </div>
        <input className="input input-bordered input-sm w-64" placeholder="جستجو…"
               value={filter} onChange={(e) => setFilter(e.target.value)} />
      </div>

      {view === "grid" && (
        <div className="overflow-x-auto card bg-base-100 shadow p-3">
          <table className="table table-sm table-fixed w-full">
            <thead>
              <tr>
                <th className="w-24">ساعت</th>
                {DAYS.map((day) => <th key={day} className="text-center">{day}</th>)}
              </tr>
            </thead>
            <tbody>
              {ORDINALS.map((ordinal) => (
                <tr key={ordinal}>
                  <th className="text-xs font-normal">{`${8 + ordinal * 2}:00`}</th>
                  {DAYS.map((_, day) => {
                    const items = cells.get(`${day}-${ordinal}`) ?? [];
                    const isNoon = ordinal === 2;
                    return (
                      <td key={day} className={`align-top p-1 ${isNoon ? "bg-warning/10" : ""}`}>
                        <div className="space-y-1">
                          {items.map((row, i) => (
                            <div key={i} className="rounded bg-primary/10 border border-primary/30 p-1 text-[11px] leading-tight">
                              <div className="font-bold truncate">{row.course_name}</div>
                              <div className="truncate">{row.teacher_name}</div>
                              <div className="text-base-content/60 truncate">{row.room_name}</div>
                              <div className="text-base-content/50 truncate">{row.group_names}</div>
                            </div>
                          ))}
                          {items.length === 0 && <div className="h-6" />}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {view === "flat" && (
        <div className="overflow-x-auto card bg-base-100 shadow">
          <table className="table table-zebra table-sm">
            <thead>
              <tr>
                <th>روز</th><th>شروع</th><th>پایان</th><th>درس</th><th>گروه درس</th>
                <th>استاد</th><th>کلاس</th><th>گروه دانشجویی</th><th>جمعیت</th><th>هفته</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((row, index) => (
                <tr key={index}>
                  <td>{row.day_name}</td>
                  <td className="font-mono">{row.start_time}</td>
                  <td className="font-mono">{row.end_time}</td>
                  <td>{row.course_name}</td>
                  <td className="font-mono text-xs">{row.section_code}</td>
                  <td>{row.teacher_name}</td>
                  <td>{row.room_name}</td>
                  <td>{row.group_names}</td>
                  <td>{row.population}</td>
                  <td>{row.week_parity}</td>
                </tr>
              ))}
              {report.isSuccess && filtered.length === 0 && (
                <tr><td colSpan={10} className="text-center py-6 text-base-content/60">
                  برنامه‌ای یافت نشد.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {(view === "teacher" || view === "group" || view === "room") && (
        <GroupedView
          view={view}
          report={report.data}
          filter={filter}
        />
      )}

      {(report.data?.unassigned ?? []).length > 0 && (
        <div className="card bg-error/10 border border-error p-4 space-y-2">
          <h2 className="font-bold text-error">جلسات تخصیص‌نیافته</h2>
          <ul className="text-sm list-disc pr-6">
            {(report.data?.unassigned ?? []).slice(0, 20).map((row, i) => (
              <li key={i}>{row.course_name} — جلسه {row.meeting_index + 1}: {row.reason}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "ok" | "warn" }) {
  return (
    <div className="stat bg-base-100 shadow rounded-box">
      <div className="stat-title text-xs">{label}</div>
      <div className={`stat-value text-2xl ${tone === "warn" ? "text-warning" : tone === "ok" ? "text-success" : ""}`}>
        {value}
      </div>
    </div>
  );
}

type GroupedKind = "teacher" | "group" | "room";

const SECTION_TITLES: Record<GroupedKind, string> = {
  teacher: "استاد",
  group: "گروه",
  room: "کلاس فیزیکی"
};

/**
 * یک بخش تاشو برای هر استاد/گروه/کلاس با شبکهٔ هفتگی اختصاصی.
 * نمای مسطح برای خواندن یک استاد در یک نگاه کاربردی نیست؛ هر موجودیت
 * باید جدول روز×ساعت خودش را داشته باشد.
 */
function GroupedView({
  view,
  report,
  filter
}: {
  view: GroupedKind;
  report: Report | undefined;
  filter: string;
}) {
  const groups = useMemo(() => {
    if (!report) return [] as [string, ScheduleRow[]][];
    const source =
      view === "teacher" ? report.by_teacher : view === "group" ? report.by_group : report.by_room;
    const needle = filter.trim();
    return Object.entries(source)
      .filter(([name]) => !needle || name.includes(needle))
      .sort(([a], [b]) => a.localeCompare(b, "fa"));
  }, [report, view, filter]);

  if (!report) return null;

  return (
    <div className="space-y-3">
      {groups.length === 0 && (
        <div className="card bg-base-100 shadow p-6 text-center text-base-content/60">
          موردی یافت نشد.
        </div>
      )}
      {groups.map(([name, rows]) => {
        const cells = new Map<string, ScheduleRow[]>();
        for (const row of rows) {
          const key = `${row.day}-${row.ordinal}`;
          cells.set(key, [...(cells.get(key) ?? []), row]);
        }
        const days = [...new Set(rows.map((r) => r.day))].sort((a, b) => a - b);
        return (
          <details key={name} className="card bg-base-100 shadow" open>
            <summary className="cursor-pointer p-4 font-bold flex items-center gap-2">
              <span className="text-xs text-base-content/50">{SECTION_TITLES[view]}:</span>
              <span>{name}</span>
              <span className="badge badge-ghost badge-sm mr-auto">
                {rows.length} جلسه · {days.length} روز
              </span>
            </summary>
            <div className="px-3 pb-3 overflow-x-auto">
              <table className="table table-sm table-fixed w-full">
                <thead>
                  <tr>
                    <th className="w-20">ساعت</th>
                    {days.map((day) => (
                      <th key={day} className="text-center text-xs">{DAYS[day]}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {ORDINALS.map((ordinal) => (
                    <tr key={ordinal}>
                      <th className="text-[11px] font-normal">{`${8 + ordinal * 2}:00`}</th>
                      {days.map((day) => {
                        const items = cells.get(`${day}-${ordinal}`) ?? [];
                        const isNoon = ordinal === 2;
                        return (
                          <td key={day} className={`align-top p-1 ${isNoon ? "bg-warning/10" : ""}`}>
                            <div className="space-y-1">
                              {items.map((row, i) => (
                                <div key={i} className="rounded bg-primary/10 border border-primary/30 p-1 text-[11px] leading-tight">
                                  <div className="font-bold truncate">{row.course_name}</div>
                                  <div className="truncate text-base-content/70">
                                    {view === "teacher" ? row.group_names : row.teacher_name}
                                  </div>
                                  <div className="truncate text-base-content/50">
                                    {view === "room" ? row.group_names : row.room_name}
                                  </div>
                                </div>
                              ))}
                              {items.length === 0 && <div className="h-5" />}
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        );
      })}
    </div>
  );
}
