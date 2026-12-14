import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { TimetableGrid } from "../components/TimetableGrid";
import { api, type Report, type ScheduleRow } from "../lib/api";
import { DAYS, GOAL_LABELS, colorFor, fa, fold, weekLabel } from "../lib/format";

type View = "grid" | "flat" | "teacher" | "group" | "room" | "cohorts";

const VIEWS: { key: View; label: string }[] = [
  { key: "grid", label: "شبکهٔ هفتگی" },
  { key: "flat", label: "فهرست کامل" },
  { key: "teacher", label: "برنامهٔ استاد" },
  { key: "group", label: "برنامهٔ گروه" },
  { key: "room", label: "برنامهٔ کلاس" },
  { key: "cohorts", label: "بهینه‌سازی رشته و ورودی" }
];

export function ReportPage() {
  const { runId, projectId } = useParams();
  const [view, setView] = useState<View>("grid");
  const [filter, setFilter] = useState("");

  const report = useQuery({ queryKey: ["report", runId], queryFn: () => api.report(runId!) });
  const goals = useQuery({ queryKey: ["goals", runId], queryFn: () => api.runGoals(runId!) });

  const flat = useMemo<ScheduleRow[]>(() => {
    const rows = report.data?.schedule ?? [];
    const needle = fold(filter);
    if (!needle) return rows;
    return rows.filter((row) =>
      fold([row.course_name, row.teacher_name, row.group_names, row.room_name, row.section_code].join(" "))
        .includes(needle)
    );
  }, [report.data, filter]);

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <div className="text-xs text-base-content/50 flex items-center gap-2">
            <Link className="link link-hover" to={`/projects/${projectId}`}>بازگشت به پروژه</Link>
            <span>/</span>
            <span className="font-mono">{runId?.slice(0, 8)}</span>
          </div>
          <h1 className="text-2xl font-bold">برنامهٔ اجراشده</h1>
        </div>
        <a className="btn btn-sm btn-success" href={api.exportUrl(runId!)}>خروجی Excel</a>
      </div>

      {report.data && <details className="card bg-base-100 p-4"><summary>سیاست و نتیجهٔ این اجرا</summary>
        <p>وضعیت اجرا: {report.data.status ?? 'ثبت نشده'}</p><p>ترتیب هدف‌ها: {report.data.policy?.enabled_goals.map(g=>GOAL_LABELS[g]??g).join('، ') ?? 'ثبت نشده'}</p>
        {report.data.unassigned?.map(s=><p key={`${s.section_id}-${s.meeting_index}`}>{s.course_name}: {s.reason}</p>)}
      </details>}
      {goals.data && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MiniStat label="جلسات" value={`${fa(goals.data.metrics.scheduled_sessions)} / ${fa(goals.data.metrics.total_sessions)}`} />
          <MiniStat label="جلسات تخصیص‌نیافته" value={fa(goals.data.metrics.unassigned_sessions)} />
          <MiniStat label="اشغال کلاس‌های تخصیص‌یافته" value={goals.data.metrics.room_fill_pct == null ? 'ثبت نشده' : `${fa(goals.data.metrics.room_fill_pct)}٪`} />
          <MiniStat label="وقفهٔ استاد" value={`${fa(goals.data.metrics.teacher_gap_hours)} ساعت`} />
          <MiniStat label="وقفهٔ دانشجو" value={`${fa(goals.data.metrics.student_gap_hours)} ساعت`} />
          <MiniStat label="کلاس ۱۲–۱۴" value={fa(goals.data.metrics.sessions_by_ordinal?.["2"] ?? 0)} />
          <MiniStat label="روزهای حضور استاد" value={fa(goals.data.metrics.teacher_presence_days)} />
          <MiniStat label="روزهای حضور دانشجو" value={fa(goals.data.metrics.student_presence_days)} />
          <MiniStat label="شکاف روزهای دانشجو" value={fa(goals.data.metrics.student_day_gaps ?? 0)} />
        </div>
      )}

      <div className="flex items-center gap-2 flex-wrap">
        <div role="tablist" className="tabs tabs-boxed">
          {VIEWS.map((item) => (
            <button
              key={item.key}
              role="tab"
              className={`tab ${view === item.key ? "tab-active" : ""}`}
              onClick={() => setView(item.key)}
            >
              {item.label}
            </button>
          ))}
        </div>
        {view !== "grid" && (
          <input
            className="input input-bordered input-sm w-64"
            placeholder="جستجو…"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          />
        )}
      </div>

      {view === "grid" && (
        <div className="card bg-base-100 shadow">
          <div className="card-body p-4">
            {report.data ? <TimetableGrid rows={report.data.schedule} /> : <p className="p-6 text-center text-base-content/60">در حال بارگذاری…</p>}
          </div>
        </div>
      )}

      {view === "flat" && (
        <div className="overflow-x-auto card bg-base-100 shadow">
          <table className="table table-zebra table-sm">
            <thead>
              <tr>
                <th>روز</th><th>ساعت</th><th>درس</th><th>گروه درس</th><th>استاد</th>
                <th>کلاس</th><th>گروه دانشجویی</th><th>جمعیت</th><th>هفته</th><th>گروه آموزشی</th>
              </tr>
            </thead>
            <tbody>
              {flat.map((row, index) => (
                <tr key={index}>
                  <td>{DAYS[row.day] ?? row.day_name}</td>
                  <td className="font-mono text-xs">{row.start_time}–{row.end_time}</td>
                  <td className="font-medium">{row.course_name}</td>
                  <td className="font-mono text-xs">{row.section_code}</td>
                  <td>{row.teacher_name || "—"}</td>
                  <td className="text-xs">{row.room_name}</td>
                  <td className="text-xs">{row.group_names || "—"}</td>
                  <td>{fa(row.population)}</td>
                  <td className="text-xs">{weekLabel(row.weeks)}</td>
                  <td>
                    <span className="badge badge-sm text-white" style={{ backgroundColor: colorFor(row.department || "—") }}>
                      {row.department || "—"}
                    </span>
                  </td>
                </tr>
              ))}
              {report.isSuccess && flat.length === 0 && (
                <tr><td colSpan={10} className="text-center py-6 text-base-content/60">برنامه‌ای یافت نشد.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {(view === "teacher" || view === "group" || view === "room") && (
        <GroupedView view={view} report={report.data} filter={filter} />
      )}

      {view === "cohorts" && (
        <div className="card bg-base-100 shadow">
          <div className="card-body p-4 space-y-3">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h2 className="font-bold">کیفیت برنامه به تفکیک رشته و ورودی (گروه دانشجویی)</h2>
              <span className="text-xs text-base-content/60">
                هر رشته و ورودی به‌طور مستقل برای کمترین روز حضور، پیاپی بودن روزها و حداقل بیکاری بهینه می‌شود
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="table table-zebra table-sm">
                <thead>
                  <tr>
                    <th>رشته</th>
                    <th>گروه / ورودی</th>
                    <th>جمعیت</th>
                    <th>تعداد روز حضور</th>
                    <th>پیاپی بودن روزها</th>
                    <th>روزهای حضور</th>
                    <th>وقفهٔ بیکاری</th>
                  </tr>
                </thead>
                <tbody>
                  {(goals.data?.group_breakdown ?? [])
                    .filter((g) => !filter.trim() || `${g.program_name} ${g.group_name}`.includes(filter.trim()))
                    .map((g) => (
                      <tr key={g.group_id}>
                        <td className="font-medium">{g.program_name || "—"}</td>
                        <td>{g.group_name}</td>
                        <td>{fa(g.population)} نفر</td>
                        <td>
                          <span className="badge badge-sm badge-outline">{fa(g.presence_days)} روز</span>
                        </td>
                        <td>
                          {g.day_gaps === 0 ? (
                            <span className="badge badge-sm badge-success">پیاپی (بدون شکاف)</span>
                          ) : (
                            <span className="badge badge-sm badge-warning">{fa(g.day_gaps)} روز فاصله</span>
                          )}
                        </td>
                        <td className="text-xs">
                          {g.active_days.map((d) => DAYS[d] ?? d).join("، ") || "—"}
                        </td>
                        <td>{fa(g.gap_hours)} ساعت</td>
                      </tr>
                    ))}
                  {(goals.data?.group_breakdown ?? []).length === 0 && (
                    <tr>
                      <td colSpan={7} className="text-center py-6 text-base-content/60">
                        جزئیات تفکیک‌شده برای این اجرا ثبت نشده است (اجرای جدیدی انجام دهید).
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {(report.data?.unassigned ?? []).length > 0 && (
        <div className="card bg-error/10 border border-error">
          <div className="card-body p-4 space-y-2">
            <h2 className="font-bold text-error">جلسات بدون زمان ({fa(report.data!.unassigned.length)})</h2>
            <ul className="text-sm list-disc pr-6 space-y-1">
              {report.data!.unassigned.slice(0, 20).map((row, index) => (
                <li key={index}>{row.course_name} — جلسهٔ {fa(row.meeting_index + 1)}: {row.reason}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}

function MiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body p-3">
        <span className="text-xs text-base-content/60">{label}</span>
        <span className="text-xl font-bold">{value}</span>
      </div>
    </div>
  );
}

function GroupedView({ view, report, filter }: { view: "teacher" | "group" | "room"; report?: Report; filter: string }) {
  const groups = useMemo(() => {
    if (!report) return [] as [string, ScheduleRow[]][];
    const source = view === "teacher" ? report.by_teacher : view === "group" ? report.by_group : report.by_room;
    const needle = fold(filter);
    return Object.entries(source)
      .filter(([name]) => !needle || fold(name).includes(needle))
      .sort(([a], [b]) => a.localeCompare(b, "fa"));
  }, [report, view, filter]);

  if (!report) return null;
  const title = view === "teacher" ? "استاد" : view === "group" ? "گروه" : "کلاس";

  return (
    <div className="space-y-2">
      {groups.map(([name, rows]) => {
        const cells = new Map<string, ScheduleRow[]>();
        for (const row of rows) {
          const key = `${row.day}-${row.ordinal}`;
          const bucket = cells.get(key);
          if (bucket) bucket.push(row);
          else cells.set(key, [row]);
        }
        const days = [...new Set(rows.map((row) => row.day))].sort((a, b) => a - b);
        const color = colorFor(view === "teacher" ? "استاد" : name);
        return (
          <details key={name} className="card bg-base-100 shadow" open={groups.length === 1}>
            <summary className="cursor-pointer p-3 font-bold flex items-center gap-2" style={{ borderRight: `4px solid ${color}` }}>
              <span className="text-xs text-base-content/50">{title}:</span>
              <span>{name}</span>
              <span className="badge badge-ghost badge-sm mr-auto">{fa(rows.length)} جلسه · {fa(days.length)} روز</span>
            </summary>
            <div className="px-2 pb-2 overflow-x-auto">
              <table className="table table-xs table-fixed w-full">
                <thead>
                  <tr>
                    <th className="w-16">ساعت</th>
                    {days.map((day) => <th key={day} className="text-center text-xs">{DAYS[day]}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {[0, 1, 2, 3, 4, 5].map((ordinal) => (
                    <tr key={ordinal}>
                      <th className="text-[11px] font-normal text-center">{`${8 + ordinal * 2}–${10 + ordinal * 2}`}</th>
                      {days.map((day) => {
                        const items = cells.get(`${day}-${ordinal}`) ?? [];
                        return (
                          <td key={day} className={`align-top p-1 ${ordinal === 2 ? "bg-warning/10" : ""}`}>
                            <div className="space-y-1">
                              {items.map((row, index) => (
                                <div key={index} className="rounded border-r-2 bg-base-200/60 p-1 text-[11px] leading-tight"
                                     style={{ borderRightColor: color }}>
                                  <div className="font-bold truncate">{row.course_name}</div>
                                  <div className="truncate text-base-content/60">
                                    {view === "teacher" ? row.group_names : row.teacher_name}
                                  </div>
                                  <div className="truncate text-base-content/45">{row.room_name}</div>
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
      {groups.length === 0 && (
        <div className="card bg-base-100 shadow p-6 text-center text-base-content/60">موردی یافت نشد.</div>
      )}
    </div>
  );
}