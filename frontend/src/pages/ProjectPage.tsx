import { useEffect, useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { PlanningPolicyPanel } from "../components/PlanningPolicyPanel";
import { RunPanel } from "../components/RunPanel";
import { canPlan, useMe } from "../lib/roles";
import { TimetableGrid } from "../components/TimetableGrid";
import {
  api, type Goal, type Metrics, type PrecheckItem, type Report, type ScheduleRow, type SectionRow
} from "../lib/api";
import {
  DAYS, GOAL_HINTS, GOAL_LABELS, ORDINALS, STATUS_LABELS, colorFor, fa, fold, slotLabel
} from "../lib/format";

type Tab = "overview" | "schedule" | "quality" | "sections" | "teachers" | "rooms";

const RUN_STATUS_LABELS: Record<string, string> = {
  completed: "کامل",
  failed: "ناموفق",
  running: "در حال اجرا",
  queued: "در انتظار"
};

const TABS: { key: Tab; label: string }[] = [
  { key: "overview", label: "نمای کلی" },
  { key: "schedule", label: "برنامهٔ هفتگی" },
  { key: "quality", label: "کیفیت و اهداف" },
  { key: "sections", label: "دروس" },
  { key: "teachers", label: "اساتید" },
  { key: "rooms", label: "کلاس‌ها" }
];

export function ProjectPage() {
  const planner = canPlan(useMe());
  const { projectId } = useParams();
  const pid = Number(projectId);
  const [tab, setTab] = useState<Tab>("overview");
  const [runId, setRunId] = useState<string | null>(null);

  useEffect(() => {
    setRunId(null);
  }, [pid]);

  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const terms = useQuery({ queryKey: ["terms"], queryFn: api.terms });
  const precheck = useQuery({ queryKey: ["precheck", pid], queryFn: () => api.precheck(pid) });
  const latest = useQuery({ queryKey: ["latestRun", pid], queryFn: () => api.latestRun(pid) });
  const runs = useQuery({ queryKey: ["runs", pid], queryFn: () => api.runs(pid) });

  const activeRun = runId ?? latest.data?.run_id ?? null;

  const report = useQuery({
    queryKey: ["report", activeRun],
    queryFn: () => api.report(activeRun!),
    enabled: Boolean(activeRun)
  });
  const goals = useQuery({
    queryKey: ["goals", activeRun],
    queryFn: () => api.runGoals(activeRun!),
    enabled: Boolean(activeRun)
  });

  const project = projects.data?.find((item) => item.id === pid);
  const term = terms.data?.find((item) => item.id === project?.term_id);
  const { blocking, warnings } = useMemo(() => {
    const items = precheck.data ?? [];
    return {
      blocking: items.filter((item) => item.severity === "blocking"),
      warnings: items.filter((item) => item.severity !== "blocking")
    };
  }, [precheck.data]);
  const metrics = goals.data?.metrics;
  const summary = report.data?.summary;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-xs text-base-content/50">
            <Link to="/projects" className="link link-hover">{planner ? "پروژه‌ها" : "ترم‌ها"}</Link>
            <span>/</span>
            <span>{term?.code ?? "—"}</span>
          </div>
          <h1 className="text-2xl font-bold">{project?.name ?? "پروژه"}</h1>
          <p className="text-sm text-base-content/60">
            {summary
              ? `${fa(summary.sessions)} جلسه · ${fa(summary.departments)} گروه آموزشی · ${fa(summary.rooms_used)} کلاس`
              : "داده‌های آموزشی، پیش‌نیازها و اجرای بهینه‌سازی"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {activeRun && (
            <Link className="btn btn-sm btn-outline" to={`/projects/${pid}/runs/${activeRun}`}>
              گزارش کامل
            </Link>
          )}
          {activeRun && (
            <a className="btn btn-sm btn-outline" href={api.exportUrl(activeRun)}>خروجی Excel</a>
          )}
          {project?.is_active !== false && (
            <Link className="btn btn-sm btn-ghost" to={`/projects/${pid}/setup`}>تنظیمات پیش‌نیاز</Link>
          )}
        </div>
      </div>

      {project && !project.is_active && (
        <div className="alert alert-warning py-2.5 text-sm">
          <span>این پروژه <strong>آرشیو شده</strong> و غیرقابل تغییر است؛ فقط مشاهدهٔ گزارش‌ها و دریافت خروجی Excel مجاز است.</span>
        </div>
      )}

      <div role="tablist" className="tabs tabs-boxed">
        {TABS.map((item) => (
          <button
            key={item.key}
            role="tab"
            className={`tab ${tab === item.key ? "tab-active" : ""}`}
            onClick={() => setTab(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Kpi
              label="جلسات زمان‌بندی‌شده"
              value={metrics ? `${fa(metrics.scheduled_sessions)} / ${fa(metrics.total_sessions)}` : "—"}
              tone={metrics ? (metrics.unassigned_sessions === 0 ? "ok" : "warn") : undefined}
            />
            <Kpi
              label="وقفهٔ بیکاری استاد"
              value={metrics ? `${fa(metrics.teacher_gap_hours)} ساعت` : "—"}
              tone={metrics ? (metrics.teacher_gap_hours > 0 ? "warn" : "ok") : undefined}
            />
            <Kpi label="کلاس در ۱۲–۱۴" value={metrics ? fa(metrics.sessions_by_ordinal?.["2"] ?? 0) : "—"} />
            <Kpi label="روزهای حضور استاد" value={metrics ? fa(metrics.teacher_presence_days) : "—"} />
          </div>

          {planner && project?.is_active !== false && <PlanningPolicyPanel key={pid} projectId={pid}/>}
          {planner && project?.is_active !== false && <RunPanel
            projectId={pid}
            disabled={blocking.length > 0}
            disabledReason={blocking.length ? `ابتدا ${fa(blocking.length)} مانع پیش‌نیاز را رفع کنید.` : undefined}
            onCompleted={(id) => setRunId(id)}
          />}

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="card bg-base-100 shadow">
              <div className="card-body p-4">
                <h2 className="card-title text-base">توزیع جلسات در روز</h2>
                <BarChart
                  values={DAYS.slice(0, 6).map((day, index) => ({
                    label: day,
                    value: summary?.per_day?.[String(index)] ?? summary?.per_day?.[day] ?? 0
                  }))}
                />
              </div>
            </div>
            <div className="card bg-base-100 shadow">
              <div className="card-body p-4">
                <h2 className="card-title text-base">توزیع جلسات در بازه‌ها</h2>
                <BarChart
                  highlight={2}
                  values={ORDINALS.map((ordinal) => ({
                    label: slotLabel(ordinal),
                    value: summary?.per_ordinal?.[String(ordinal)] ?? 0
                  }))}
                />
                <p className="text-xs text-base-content/50">بازهٔ ۱۲–۱۴ در هدف سوم کمینه می‌شود.</p>
              </div>
            </div>
          </div>

          <div className="card bg-base-100 shadow">
            <div className="card-body p-4 space-y-2">
              <div className="flex items-center gap-2">
                <h2 className="card-title text-base">پیش‌نیازها</h2>
                <span className={`badge badge-sm ${blocking.length ? "badge-error" : "badge-success"}`}>
                  {blocking.length ? `${fa(blocking.length)} مانع` : "آمادهٔ اجرا"}
                </span>
                <button className="btn btn-xs btn-ghost mr-auto" onClick={() => precheck.refetch()}>بازبینی</button>
              </div>
              <ProblemList problems={blocking} tone="error" />
              <ProblemList problems={warnings} tone="warning" />
              {blocking.length > 0 && (
                <Link className="btn btn-xs btn-outline w-fit" to={`/projects/${pid}/setup`}>
                  رفتن به پیش‌نیازها برای رفع مانع
                </Link>
              )}
              {blocking.length === 0 && warnings.length === 0 && (
                <p className="text-sm text-base-content/60">هیچ مشکلی یافت نشد.</p>
              )}
            </div>
          </div>

          {latest.isSuccess && !activeRun && (
            <div className="alert alert-info">
              {planner ? "پس از بررسی پیش‌نیازها، «شروع برنامه‌ریزی» را بزنید." : "هنوز برنامه‌ای برای این ترم تولید نشده است."}
            </div>
          )}
        </div>
      )}

      {tab === "schedule" && (
        <div className="card bg-base-100 shadow">
          <div className="card-body p-4">
            {report.data
              ? <TimetableGrid rows={report.data.schedule} />
              : <EmptyState hasRun={Boolean(activeRun)} loading={report.isLoading} />}
          </div>
        </div>
      )}

      {tab === "quality" && (
        <div className="space-y-4">
          <div className="card bg-base-100 shadow">
            <div className="card-body p-4 space-y-2">
              <h2 className="card-title text-base">تاریخچهٔ اجراها</h2>
              {runs.data?.length ? (
                <div className="divide-y divide-base-200">
                  {runs.data.map((run) => (
                    <div key={run.run_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 text-sm">
                      <span className="font-mono text-xs text-base-content/50">{run.run_id.slice(0, 8)}</span>
                      <span className="text-xs text-base-content/70" dir="ltr">
                        {run.finished_at || run.started_at
                          ? new Date(run.finished_at || run.started_at || "").toLocaleString("fa-IR")
                          : "—"}
                      </span>
                      <span className={`badge badge-sm ${
                        run.status === "completed" ? "badge-success"
                          : run.status === "failed" ? "badge-error" : "badge-ghost"
                      }`}>
                        {RUN_STATUS_LABELS[run.status] ?? run.status}
                      </span>
                      <span className="text-xs">جلسات: {fa(run.metrics.scheduled_sessions ?? 0)}</span>
                      <span className="text-xs">وقفهٔ استاد: {fa(run.metrics.teacher_gap_hours ?? 0)}</span>
                      {run.run_id === activeRun && <span className="badge badge-sm badge-outline">نمایش‌داده‌شده</span>}
                      <Link className="link link-primary text-xs mr-auto" to={`/projects/${pid}/runs/${run.run_id}`}>
                        گزارش
                      </Link>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-base-content/60">هنوز اجرایی برای این پروژه ثبت نشده است.</p>
              )}
            </div>
          </div>
          {goals.data ? (
            <>
              <div className="card bg-base-100 shadow">
                <div className="card-body p-4 space-y-2">
                  <h2 className="card-title text-base">دستیابی به اهداف (به ترتیب اولویت)</h2>
                  <div className="overflow-x-auto">
                    <table className="table table-sm">
                      <thead>
                        <tr><th className="w-10">#</th><th>هدف</th><th>مقدار</th><th>وضعیت</th><th>توضیح</th></tr>
                      </thead>
                      <tbody>
                        {goals.data.goals.map((goal: Goal, index: number) => (
                          <tr key={goal.name}>
                            <td className="text-base-content/50">{fa(index + 1)}</td>
                            <td className="font-medium">{GOAL_LABELS[goal.name] ?? goal.name}</td>
                            <td className="font-mono">{goal.value === null ? "—" : fa(goal.value)}</td>
                            <td>
                              <span className={`badge badge-sm ${
                                goal.value === null ? "badge-ghost"
                                  : goal.status === "optimal" ? "badge-success"
                                    : goal.status === "feasible" ? "badge-warning" : "badge-ghost"
                              }`}>
                                {STATUS_LABELS[goal.status] ?? goal.status}
                              </span>
                            </td>
                            <td className="text-xs text-base-content/60">{GOAL_HINTS[goal.name] ?? ""}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
              <MetricsCard metrics={metrics} />
            </>
          ) : <EmptyState hasRun={Boolean(activeRun)} loading={goals.isLoading} />}
        </div>
      )}

      {tab === "sections" && <SectionsTab projectId={pid} />}
      {tab === "teachers" && (
        <TeachersTab report={report.data} loading={report.isLoading} hasRun={Boolean(activeRun)} />
      )}
      {tab === "rooms" && (
        <RoomsTab report={report.data} loading={report.isLoading} hasRun={Boolean(activeRun)} />
      )}
    </section>
  );
}

function Kpi({ label, value, tone }: { label: string; value: string; tone?: "ok" | "warn" }) {
  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body p-4">
        <span className="text-xs text-base-content/60">{label}</span>
        <span className={`text-2xl font-bold ${
          tone === "warn" ? "text-warning" : tone === "ok" ? "text-success" : ""
        }`}>{value}</span>
      </div>
    </div>
  );
}

function BarChart({ values, highlight }: { values: { label: string; value: number }[]; highlight?: number }) {
  const max = Math.max(1, ...values.map((item) => item.value));
  return (
    <div className="flex items-end gap-2 h-40 pt-2">
      {values.map((item, index) => (
        <div key={item.label} className="flex-1 flex flex-col items-center gap-1">
          <span className="text-[10px] text-base-content/60">{fa(item.value)}</span>
          <div
            className={`w-full rounded-t ${index === highlight ? "bg-warning/70" : "bg-primary/70"}`}
            style={{ height: `${Math.max(2, (item.value / max) * 110)}px` }}
            title={`${item.label}: ${item.value}`}
          />
          <span className="text-[10px] text-base-content/50 whitespace-nowrap">{item.label}</span>
        </div>
      ))}
    </div>
  );
}

function ProblemList({ problems, tone }: { problems: PrecheckItem[]; tone: "error" | "warning" }) {
  if (problems.length === 0) return null;
  const color = tone === "error" ? "text-error" : "text-warning";
  return (
    <ul className={`list-disc pr-5 text-sm space-y-1 ${color}`}>
      {problems.slice(0, 6).map((item, index) => (
        <li key={index}>{item.message}</li>
      ))}
      {problems.length > 6 && <li className="text-base-content/50">و {fa(problems.length - 6)} مورد دیگر…</li>}
    </ul>
  );
}

function EmptyState({ hasRun, loading }: { hasRun: boolean; loading: boolean }) {
  if (loading) return <div className="p-8 text-center text-base-content/60">در حال بارگذاری…</div>;
  return (
    <div className="p-10 text-center space-y-2">
      <p className="text-base-content/70">
        {hasRun ? "برنامهٔ این اجرا در دسترس نیست." : "هنوز برنامه‌ای برای این ترم تولید نشده است."}
      </p>

    </div>
  );
}

function MetricsCard({ metrics }: { metrics?: Metrics }) {
  if (!metrics) return null;
  const rows: [string, string][] = [
    ["کل جلسات", fa(metrics.total_sessions)],
    ["زمان‌بندی‌شده", fa(metrics.scheduled_sessions)],
    ["بدون زمان", fa(metrics.unassigned_sessions)],
    ["وقفهٔ استاد", `${fa(metrics.teacher_gap_hours)} ساعت`],
    ["وقفهٔ دانشجو", `${fa(metrics.student_gap_hours)} ساعت-نفر`],
    ["روزهای حضور استاد", fa(metrics.teacher_presence_days)],
    ["روزهای حضور دانشجو", fa(metrics.student_presence_days)],
    ["صندلی هدررفته", fa(metrics.room_waste_seats)]
  ];
  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body p-4">
        <h2 className="card-title text-base">سنجه‌های کیفیت</h2>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {rows.map(([label, value]) => (
            <div key={label} className="rounded-lg border border-base-300 p-2">
              <div className="text-xs text-base-content/55">{label}</div>
              <div className="font-bold">{value}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function SectionsTab({ projectId }: { projectId: number }) {
  const [query, setQuery] = useState("");
  const [department, setDepartment] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [debouncedDept, setDebouncedDept] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedQuery(query);
      setDebouncedDept(department);
    }, 250);
    return () => window.clearTimeout(t);
  }, [query, department]);

  const view = useQuery({
    queryKey: ["sectionsView", projectId, debouncedQuery, debouncedDept, page],
    queryFn: () => api.sectionsView(projectId, { q: debouncedQuery, department: debouncedDept, page, size: 50 }),
    placeholderData: keepPreviousData
  });

  const pages = Math.max(1, Math.ceil((view.data?.total ?? 0) / 50));

  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body p-4 space-y-3">
        <div className="flex flex-wrap items-end gap-2">
          <label className="form-control flex-1 min-w-48">
            <span className="label-text text-xs mb-1">جستجو در نام/کد درس و گروه</span>
            <input
              className="input input-bordered input-sm"
              value={query}
              onChange={(event) => { setQuery(event.target.value); setPage(1); }}
              placeholder="مثلاً: مدیریت"
            />
          </label>
          <label className="form-control w-56">
            <span className="label-text text-xs mb-1">گروه آموزشی</span>
            <input
              className="input input-bordered input-sm"
              value={department}
              onChange={(event) => { setDepartment(event.target.value); setPage(1); }}
              placeholder="نام گروه آموزشی"
            />
          </label>
          <span className="text-xs text-base-content/60">{fa(view.data?.total ?? 0)} بخش</span>
        </div>

        <div className="overflow-x-auto">
          <table className="table table-sm table-zebra">
            <thead>
              <tr>
                <th>درس</th><th>کد</th><th>گروه</th><th>استاد</th><th>واحد</th>
                <th>هفته</th><th>جمعیت</th><th>جلسه</th><th>گروه آموزشی</th>
              </tr>
            </thead>
            <tbody>
              {(view.data?.items ?? []).map((row: SectionRow) => (
                <tr key={row.id}>
                  <td className="font-medium">{row.course_name}</td>
                  <td className="font-mono text-xs">{row.course_code}</td>
                  <td className="font-mono text-xs">{row.code}</td>
                  <td>{row.teacher_name || <span className="text-warning">بدون استاد</span>}</td>
                  <td>{fa(row.units)}</td>
                  <td className="text-xs">{row.week_parity}</td>
                  <td>{fa(row.population)}</td>
                  <td>{fa(row.meetings)}</td>
                  <td>
                    <span className="badge badge-sm text-white" style={{ backgroundColor: colorFor(row.department || "—") }}>
                      {row.department || "—"}
                    </span>
                  </td>
                </tr>
              ))}
              {view.isSuccess && (view.data?.items ?? []).length === 0 && (
                <tr><td colSpan={9} className="text-center py-6 text-base-content/60">بخشی یافت نشد.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center gap-2">
          <button className="btn btn-xs" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>قبلی</button>
          <span className="text-xs">صفحهٔ {fa(page)} از {fa(pages)}</span>
          <button className="btn btn-xs" disabled={page >= pages} onClick={() => setPage((value) => value + 1)}>بعدی</button>
        </div>
      </div>
    </div>
  );
}

function TeachersTab({ report, loading, hasRun }: { report?: Report; loading: boolean; hasRun: boolean }) {
  const [query, setQuery] = useState("");
  const allRows = useMemo(() => {
    const teacher = report?.by_teacher ?? {};
    return Object.entries(teacher)
      .map(([name, items]) => ({
        name,
        sessions: items.length,
        days: new Set(items.map((row) => row.day)).size,
        layout: layoutGroups(items)
      }))
      .sort((a, b) => b.sessions - a.sessions);
  }, [report]);
  const rows = useMemo(() => {
    const needle = fold(query);
    if (!needle) return allRows;
    return allRows.filter((row) => fold(row.name).includes(needle));
  }, [allRows, query]);

  if (!report) return <EmptyState hasRun={hasRun} loading={loading} />;
  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="card-title text-base">بار آموزشی استادان</h2>
          <span className="badge badge-sm">{fa(rows.length)} استاد</span>
          <input
            className="input input-sm input-bordered w-56 mr-auto"
            placeholder="جستجوی نام استاد…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <div className="overflow-x-auto max-h-[70vh]">
          <table className="table table-sm table-zebra">
            <thead className="sticky top-0 bg-base-200">
              <tr><th>استاد</th><th>جلسه</th><th>روز</th><th>ترکیب هفته</th></tr>
            </thead>
            <tbody>
              {rows.slice(0, 200).map((row) => (
                <tr key={row.name}>
                  <td className="font-medium">{row.name}</td>
                  <td>{fa(row.sessions)}</td>
                  <td>{fa(row.days)}</td>
                  <td className="text-xs text-base-content/60">{row.layout}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {rows.length > 200 && <p className="text-xs text-base-content/50">۲۰۰ استاد پرکار نخست نمایش داده شده است.</p>}
      </div>
    </div>
  );
}

/** خلاصهٔ روزهای حضور: «شنبه ۰،۲ · دوشنبه ۱،۴». */
function layoutGroups(items: ScheduleRow[]): string {
  const byDay = new Map<number, number[]>();
  for (const row of items) {
    const bucket = byDay.get(row.day);
    if (bucket) bucket.push(row.ordinal);
    else byDay.set(row.day, [row.ordinal]);
  }
  return [...byDay.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([day, ordinals]) => `${DAYS[day]} ${[...new Set(ordinals)].sort().join("،")}`)
    .join(" · ");
}

function RoomsTab({ report, loading, hasRun }: { report?: Report; loading: boolean; hasRun: boolean }) {
  const rooms = useMemo(() => {
    if (!report) return [];
    return Object.entries(report.by_room)
      .map(([name, items]) => ({
        name,
        sessions: items.length,
        utilization: items.length / 36,
        capacity: items[0]?.room_capacity ?? 0
      }))
      .sort((a, b) => b.sessions - a.sessions);
  }, [report]);
  if (!report) return <EmptyState hasRun={hasRun} loading={loading} />;

  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body p-4 space-y-3">
        <div className="flex items-center gap-2">
          <h2 className="card-title text-base">بهره‌برداری از کلاس‌ها</h2>
          <span className="badge badge-sm">{fa(rooms.length)} کلاس</span>
          <span className="text-xs text-base-content/50">۳۶ بازه در هفته = ۱۰۰٪</span>
        </div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {rooms.map((room) => (
            <div key={room.name} className="rounded-lg border border-base-300 p-2 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium truncate" title={room.name}>{room.name}</span>
                <span className="text-xs text-base-content/50">{fa(room.capacity)} نفر</span>
              </div>
              <progress className="progress progress-primary w-full" value={room.utilization * 100} max={100} />
              <div className="flex justify-between text-[11px] text-base-content/60">
                <span>{fa(room.sessions)} جلسه</span>
                <span>{fa(Math.round(room.utilization * 100))}٪</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}