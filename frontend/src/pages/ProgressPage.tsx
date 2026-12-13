import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { fa } from "../lib/format";

/** درصد را با رنگ وضعیت نشان می‌دهد: قرمز زیر ۵۰، زرد تا ۹۹، سبز در ۱۰۰. */
function tone(percent: number): string {
  if (percent >= 100) return "bg-success";
  if (percent >= 75) return "bg-info";
  if (percent >= 40) return "bg-warning";
  return "bg-error";
}

function Bar({ percent }: { percent: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 overflow-hidden rounded-full bg-base-300">
        <div className={`h-full ${tone(percent)}`} style={{ width: `${Math.min(100, percent)}%` }} />
      </div>
      <span className="w-10 text-left font-mono text-xs">{fa(Math.round(percent))}٪</span>
    </div>
  );
}

type Tab = "progress" | "resources";

export function ProgressPage() {
  const queryClient = useQueryClient();
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const me = useQuery({ queryKey: ["me"], queryFn: api.me });

  const [selected, setSelected] = useState<number | null>(null);
  const projectId =
    selected ??
    (projects.data ?? []).find((p) => p.is_active)?.id ??
    projects.data?.[0]?.id ??
    0;

  const [tab, setTab] = useState<Tab>("progress");
  const [department, setDepartment] = useState("");
  const [needle, setNeedle] = useState("");
  const [draftPopulations, setDraftPopulations] = useState<Record<number, number>>({});

  const progress = useQuery({
    queryKey: ["progress", projectId],
    queryFn: () => api.progress(projectId),
    enabled: projectId > 0
  });
  const rooms = useQuery({
    queryKey: ["term-rooms", projectId],
    queryFn: () => api.termRooms(projectId),
    enabled: projectId > 0 && tab === "resources"
  });
  const cohorts = useQuery({
    queryKey: ["term-cohorts", projectId],
    queryFn: () => api.termCohorts(projectId),
    enabled: projectId > 0 && tab === "resources"
  });

  useEffect(() => {
    if (cohorts.data) {
      setDraftPopulations(
        Object.fromEntries(cohorts.data.map((row) => [row.id, row.population]))
      );
    }
  }, [cohorts.data]);

  const toggleRoom = useMutation({
    mutationFn: (row: { id: number; in_term_active: boolean; note?: string }) =>
      api.setTermRoom(projectId, row.id, !row.in_term_active, row.note ?? ""),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["term-rooms", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["progress", projectId] });
    }
  });

  const saveCohorts = useMutation({
    mutationFn: () =>
      api.setTermCohorts(
        projectId,
        (cohorts.data ?? []).map((row) => ({
          group_id: row.id,
          population: Number(draftPopulations[row.id] ?? row.population),
          note: row.note
        }))
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["term-cohorts", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["progress", projectId] });
    }
  });

  const report = progress.data;
  const totals = report?.totals;
  const onlyMine = me.data?.role === "department_expert";

  const teachers = useMemo(() => {
    const rows = report?.teachers ?? [];
    const folded = needle.trim().replace(/\u200c/g, " ");
    return rows.filter((row) => {
      if (department && row.department !== department) return false;
      if (!folded) return true;
      return `${row.name} ${row.code ?? ""} ${row.national_code ?? ""}`
        .replace(/\u200c/g, " ")
        .includes(folded);
    });
  }, [report, department, needle]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-bold">پیشرفت ورود داده و آماده‌سازی ترم</h1>
        <select
          className="select select-bordered select-sm"
          value={projectId}
          onChange={(event) => setSelected(Number(event.target.value))}
        >
          {(projects.data ?? []).map((project) => (
            <option key={project.id} value={project.id}>{project.name}</option>
          ))}
        </select>
        {report && (
          <span className={`badge ${report.ready ? "badge-success" : "badge-warning"} badge-lg`}>
            {report.ready ? "آمادهٔ برنامه‌ریزی" : "داده ناقص"}
          </span>
        )}
        <div className="flex-1" />
        <div className="join">
          <button
            className={`btn btn-sm join-item ${tab === "progress" ? "btn-active" : ""}`}
            onClick={() => setTab("progress")}
          >
            پیشرفت کارشناسان
          </button>
          <button
            className={`btn btn-sm join-item ${tab === "resources" ? "btn-active" : ""}`}
            onClick={() => setTab("resources")}
          >
            کلاس‌ها و جمعیت دانشجویان
          </button>
        </div>
      </div>

      {progress.isLoading && <div className="p-10 text-center">در حال محاسبه…</div>}
      {progress.isError && (
        <div className="alert alert-error">{(progress.error as Error).message}</div>
      )}

      {report && totals && <ol aria-label="مراحل آماده‌سازی" className="grid gap-3 md:grid-cols-4">
        <li>۱. ساعت حضور: {fa(totals.with_availability)} از {fa(totals.teachers)} استاد {me.data?.role !== 'education_admin' && <Link className="link" to="/availability">ثبت حضور</Link>}</li>
        <li>۲. ارائه‌ها: {fa(totals.sections)} گروه درسی {me.data?.role !== 'education_admin' && <Link className="link" to="/offerings">انتخاب درس</Link>}</li>
        <li>۳. فضاها: {fa(totals.rooms)} کلاس {['scheduler','education_admin'].includes(me.data?.role??'') && <Link className="link" to="/rooms">مدیریت ظرفیت</Link>}</li>
        <li>۴. حل: {report.ready?'آماده':'نیازمند رفع موانع'} {me.data?.role==='scheduler'&&<Link className="link" to={`/projects/${projectId}`}>پیش‌بررسی و اجرا</Link>}</li>
      </ol>}
      {report && tab === "progress" && (
        <>
          <div className="grid gap-3 md:grid-cols-4">
            <div className="card bg-base-100 shadow-sm">
              <div className="card-body py-3">
                <span className="text-xs text-base-content/60">آمادگی کل ترم</span>
                <span className="text-3xl font-bold">{fa(Math.round(report.percent))}٪</span>
                <Bar percent={report.percent} />
              </div>
            </div>
            <div className="card bg-base-100 shadow-sm">
              <div className="card-body py-3">
                <span className="text-xs text-base-content/60">استادان با دادهٔ کامل</span>
                <span className="text-3xl font-bold">
                  {fa(totals?.complete ?? 0)}
                  <span className="text-base font-normal text-base-content/50">
                    {" "}/ {fa(totals?.teachers ?? 0)}
                  </span>
                </span>
                <span className="text-xs text-base-content/60">
                  حضور {fa(totals?.with_availability ?? 0)} — دروس {fa(totals?.with_courses ?? 0)}
                </span>
              </div>
            </div>
            <div className="card bg-base-100 shadow-sm">
              <div className="card-body py-3">
                <span className="text-xs text-base-content/60">دروس ترم (قابل برنامه‌ریزی)</span>
                <span className="text-3xl font-bold">{fa(totals?.sections ?? 0)}</span>
                <span className="text-xs text-base-content/60">
                  بدون استاد: {fa(totals?.sections_missing_teacher ?? 0)}
                </span>
              </div>
            </div>
            <div className="card bg-base-100 shadow-sm">
              <div className="card-body py-3">
                <span className="text-xs text-base-content/60">کلاس فعال / کل</span>
                <span className="text-3xl font-bold">
                  {fa((totals?.rooms ?? 0) - (totals?.rooms_inactive ?? 0))}
                  <span className="text-base font-normal text-base-content/50">
                    {" "}/ {fa(totals?.rooms ?? 0)}
                  </span>
                </span>
                <span className="text-xs text-base-content/60">
                  گروه دانشجویی با جمعیت: {fa(totals?.groups_with_population ?? 0)} از{" "}
                  {fa(totals?.groups ?? 0)}
                </span>
              </div>
            </div>
          </div>

          {report.blockers.length > 0 && (
            <div className="alert alert-warning alert-soft">
              <div>
                <div className="font-bold">تا این موارد حل نشود برنامه‌ریزی قابل اعتماد نیست:</div>
                <ul className="mr-4 mt-1 list-disc text-sm">
                  {report.blockers.map((item) => <li key={item}>{item}</li>)}
                </ul>
              </div>
            </div>
          )}

          <div className="card bg-base-100 shadow-sm">
            <div className="card-body py-3">
              <h2 className="card-title text-base">درصد پیشرفت هر گروه آموزشی</h2>
              <div className="overflow-x-auto">
                <table className="table table-sm">
                  <thead>
                    <tr>
                      <th>گروه آموزشی</th>
                      <th>استادان</th>
                      <th>برنامهٔ حضور</th>
                      <th>دروس اعلام‌شده</th>
                      <th>کامل</th>
                      <th>پیشرفت</th>
                      <th>کارشناسان</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.departments.map((row) => (
                      <tr
                        key={row.department}
                        className={`cursor-pointer hover:bg-base-200 ${department === row.department ? "bg-base-200" : ""}`}
                        onClick={() =>
                          setDepartment(department === row.department ? "" : row.department)
                        }
                      >
                        <td className="font-medium">{row.department}</td>
                        <td>{fa(row.teachers)}</td>
                        <td>{fa(row.with_availability)}</td>
                        <td>{fa(row.with_courses)}</td>
                        <td>{fa(row.complete)}</td>
                        <td><Bar percent={row.percent} /></td>
                        <td className="text-xs text-base-content/60">
                          {row.experts.length ? row.experts.join("، ") : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="card bg-base-100 shadow-sm">
            <div className="card-body py-3">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="card-title text-base">وضعیت استادان</h2>
                <span className="badge badge-ghost badge-sm">
                  {fa(teachers.length)} نفر
                </span>
                <div className="flex-1" />
                {department && (
                  <button className="btn btn-ghost btn-xs" onClick={() => setDepartment("")}>
                    حذف فیلتر {department}
                  </button>
                )}
                <select
                  className="select select-bordered select-xs"
                  value={department}
                  onChange={(event) => setDepartment(event.target.value)}
                >
                  <option value="">همهٔ گروه‌ها</option>
                  {report.departments.map((row) => (
                    <option key={row.department} value={row.department}>{row.department}</option>
                  ))}
                </select>
                <input
                  className="input input-bordered input-xs w-48"
                  placeholder="نام یا شمارهٔ استادی…"
                  value={needle}
                  onChange={(event) => setNeedle(event.target.value)}
                />
              </div>
              <div className="max-h-[28rem] overflow-y-auto">
                <table className="table table-xs">
                  <thead className="sticky top-0 bg-base-100">
                    <tr>
                      <th>استاد</th>
                      <th>شمارهٔ استادی</th>
                      <th>کد ملی</th>
                      <th>گروه</th>
                      <th>حضور</th>
                      <th>دروس</th>
                      <th>درس در ترم</th>
                      <th>وضعیت</th>
                    </tr>
                  </thead>
                  <tbody>
                    {teachers.map((row) => (
                      <tr key={row.id}>
                        <td className="whitespace-nowrap font-medium">{row.name}</td>
                        <td className="font-mono text-xs">{fa(row.code ?? "—")}</td>
                        <td className="font-mono text-xs">{fa(row.national_code ?? "—")}</td>
                        <td className="text-xs">{row.department || "—"}</td>
                        <td>
                          <span className={`badge badge-xs ${row.has_availability ? "badge-success" : "badge-error"}`}>
                            {row.has_availability ? "ثبت شده" : "ثبت نشده"}
                          </span>
                        </td>
                        <td>{fa(row.courses)}</td>
                        <td>{fa(row.sections)}</td>
                        <td>
                          {row.issues.length === 0 ? (
                            <span className="badge badge-success badge-xs">کامل</span>
                          ) : (
                            <span className="text-xs text-error">{row.issues.join("، ")}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                    {teachers.length === 0 && (
                      <tr>
                        <td colSpan={8} className="p-6 text-center text-base-content/60">
                          استادی با این مشخصات پیدا نشد.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              <div className="mt-2 text-xs text-base-content/60">
                {onlyMine
                  ? "شما فقط دادهٔ استادان گروه خودتان را می‌بینید."
                  : "برای ثبت برنامهٔ حضور و دروس هر استاد به صفحهٔ "}
                {!onlyMine && <Link className="link link-primary" to="/teachers">اساتید</Link>}
                {!onlyMine && " بروید."}
              </div>
            </div>
          </div>
        </>
      )}

      {report && tab === "resources" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="card bg-base-100 shadow-sm">
            <div className="card-body py-3">
              <h2 className="card-title text-base">کلاس‌های دانشکده در این ترم</h2>
              <p className="text-xs text-base-content/60">
                کلاس‌ها سراسری تعریف می‌شوند؛ اگر کلاسی این ترم در دسترس نیست، غیرفعالش کنید تا
                برنامه‌ریز از آن استفاده نکند.
              </p>
              <div className="max-h-[30rem] overflow-y-auto">
                <table className="table table-xs">
                  <thead className="sticky top-0 bg-base-100">
                    <tr>
                      <th>کلاس</th>
                      <th>ظرفیت</th>
                      <th>نوع</th>
                      <th>این ترم</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(rooms.data ?? []).map((room) => (
                      <tr key={room.id} className={room.in_term_active ? "" : "opacity-50"}>
                        <td className="font-medium">{room.name}</td>
                        <td>{fa(room.capacity)}</td>
                        <td className="text-xs">{room.type}</td>
                        <td>
                          <input
                            type="checkbox"
                            className="toggle toggle-sm toggle-success"
                            checked={room.in_term_active}
                            disabled={toggleRoom.isPending || !room.is_active || !['education_admin','scheduler'].includes(me.data?.role ?? '')}
                            onChange={() => toggleRoom.mutate(room)}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="card bg-base-100 shadow-sm">
            <div className="card-body py-3">
              <h2 className="card-title text-base">جمعیت دانشجویان در این ترم</h2>
              <p className="text-xs text-base-content/60">
                تعداد دانشجوی هر ورودی در این ترم؛ مبنای ظرفیت کلاس و تعارض دانشجوهاست.
              </p>
              <div className="max-h-[26rem] overflow-y-auto">
                <table className="table table-xs">
                  <thead className="sticky top-0 bg-base-100">
                    <tr>
                      <th>گروه دانشجویی</th>
                      <th>رشته</th>
                      <th>ورودی</th>
                      <th>جمعیت این ترم</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(cohorts.data ?? []).map((row) => (
                      <tr key={row.id}>
                        <td className="whitespace-nowrap font-medium">{row.name}</td>
                        <td className="text-xs">{row.program}</td>
                        <td>{fa(row.entry_year)}</td>
                        <td>
                          <input
                            type="number"
                            min={1}
                            max={2000}
                            className="input input-bordered input-xs w-20"
                            value={draftPopulations[row.id] ?? row.population}
                            onChange={(event) =>
                              setDraftPopulations((prev) => ({
                                ...prev,
                                [row.id]: Number(event.target.value)
                              }))
                            }
                          />
                          {row.is_overridden && (
                            <span className="badge badge-warning badge-xs mr-2">تغییر ترمی</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-2 flex items-center gap-2">
                <button
                  className="btn btn-primary btn-sm"
                  disabled={saveCohorts.isPending}
                  onClick={() => saveCohorts.mutate()}
                >
                  ذخیرهٔ جمعیت‌ها
                </button>
                {saveCohorts.isSuccess && (
                  <span className="text-xs text-success">ذخیره شد.</span>
                )}
                {saveCohorts.isError && (
                  <span className="text-xs text-error">
                    {(saveCohorts.error as Error).message}
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}