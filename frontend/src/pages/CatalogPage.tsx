import { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { fa, fold } from "../lib/format";
import { canEditContent, canEditCourses, useMe } from "../lib/roles";
import { degreeBadgeClass } from "../components/CourseInfo";

const PAGE = 200;

type Tab = "courses" | "classrooms" | "groups" | "faculties" | "programs";

const tabs: { key: Tab; label: string; resource: string; columns: string[] }[] = [
  { key: "courses", label: "دروس", resource: "courses",
    columns: ["code", "name", "department", "degree_level", "course_type", "units", "units_practical", "required_room_type", "is_active"] },
  { key: "classrooms", label: "کلاس‌ها", resource: "classrooms",
    columns: ["code", "name", "capacity", "type", "building"] },
  { key: "groups", label: "گروه‌های دانشجویی", resource: "groups",
    columns: ["code", "name", "population", "current_semester"] },
  { key: "faculties", label: "دانشکده‌ها", resource: "faculties", columns: ["code", "name"] },
  { key: "programs", label: "رشته‌ها", resource: "programs",
    columns: ["code", "name", "degree"] },
];

const headers: Record<string, string> = {
  code: "کد", name: "نام", degree: "مقطع", units: "واحد", units_practical: "عملی",
  required_room_type: "نوع کلاس", capacity: "ظرفیت", type: "نوع", building: "ساختمان",
  population: "جمعیت", current_semester: "ترم جاری", department: "گروه آموزشی",
  degree_level: "مقطع درس", course_type: "نوع درس", is_active: "وضعیت"
};

//: برچسب فارسی برای مقادیر شمارشی؛ نمایش مقدار خام به کاربر غلط است.
const ROOM_TYPE_LABELS: Record<string, string> = {
  normal: "کلاس عادی",
  computer_site: "سایت کامپیوتر",
  lab: "آزمایشگاه",
  workshop: "کارگاه",
  gallery: "آتلیه"
};
const DEGREE_LABELS: Record<string, string> = {
  bachelor: "کارشناسی",
  master: "کارشناسی ارشد",
  phd: "دکتری",
  associate: "کاردانی"
};


const degrees = Object.keys(DEGREE_LABELS);
const ENUM_LABELS: Record<string, string> = { ...ROOM_TYPE_LABELS, ...DEGREE_LABELS };

function display(column: string, value: unknown): string {
  if (column === "is_active") return value === false ? "غیرفعال" : "فعال";
  if (value === null || value === undefined || value === "") return "—";
  const text = String(value);
  return ENUM_LABELS[text] ?? text;
}

export function CatalogPage() {
  const kinds = useQuery({queryKey:['room-kinds'],queryFn:api.roomKinds});
  const roomTypes = (kinds.data ?? []).filter(k => k.is_active).map(k=>k.code);
  const labels = Object.fromEntries((kinds.data ?? []).map(k=>[k.code,k.label]));
  const me = useMe();
  const [tab, setTab] = useState<Tab>("courses");
  const canEditTab = tab === "courses" ? canEditCourses(me) : canEditContent(me);
  const [search, setSearch] = useState("");
  const [deptFilter, setDeptFilter] = useState("");
  const [degreeFilter, setDegreeFilter] = useState("");
  const [shown, setShown] = useState(PAGE);
  const [importMsg, setImportMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const active = tabs.find((item) => item.key === tab)!;

  const queryClient = useQueryClient();
  const rows = useQuery({
    queryKey: [active.resource],
    queryFn: () => api.listAll<Record<string, unknown>>(active.resource)
  });

  const departments = useMemo(() => {
    if (tab !== "courses") return [];
    const set = new Set<string>();
    for (const r of rows.data?.items ?? []) {
      const d = String(r.department ?? "").trim();
      if (d) set.add(d);
    }
    return [...set].sort((a, b) => a.localeCompare(b, "fa"));
  }, [tab, rows.data]);

  const degreesList = useMemo(() => {
    if (tab !== "courses") return [];
    const set = new Set<string>();
    for (const r of rows.data?.items ?? []) {
      const d = String(r.degree_level ?? "").trim();
      if (d) set.add(d);
    }
    return [...set].sort((a, b) => a.localeCompare(b, "fa"));
  }, [tab, rows.data]);

  const filteredItems = useMemo(() => {
    const all = rows.data?.items ?? [];
    const q = fold(search);
    return all.filter((row) => {
      if (tab === "courses" && deptFilter && String(row.department ?? "") !== deptFilter) return false;
      if (tab === "courses" && degreeFilter && String(row.degree_level ?? "") !== degreeFilter) return false;
      if (!q) return true;
      return active.columns.some((col) => fold(String(row[col] ?? "")).includes(q));
    });
  }, [rows.data, search, deptFilter, degreeFilter, tab, active.columns]);
  const visibleItems = useMemo(() => filteredItems.slice(0, shown), [filteredItems, shown]);

  const uploadExcel = useMutation({
    mutationFn: (file: File) => api.importCoursesExcel(file),
    onSuccess: async (res) => {
      setImportMsg(
        `ورود اکسل انجام شد: ${fa(res.created)} درس جدید، ${fa(res.updated)} درس به‌روزرسانی، ${fa(res.departments.length)} گروه آموزشی.`
      );
      await Promise.all(
        ["courses", "faculties", "programs"].map((k) => queryClient.invalidateQueries({ queryKey: [k] }))
      );
    },
    onError: (err: Error) => setImportMsg(`خطا در ورود اکسل: ${err.message}`)
  });

  const [draft, setDraft] = useState<Record<string, string>>({});
  const create = useMutation({
    mutationFn: async () => {
      const payload: Record<string, unknown> = {};
      for (const [key, value] of Object.entries(draft)) {
        if (value === "") continue;
        payload[key] = ["units", "units_practical", "capacity", "population",
                        "max_sessions_per_week", "faculty_id", "program_id",
                        "entry_year", "entry_semester", "current_semester",
                        "duration_semesters", "min_population", "max_population"]
          .includes(key) ? Number(value) : value;
      }
      if (active.key === "courses") payload.code ||= `C${Date.now() % 100000}`;
      if (active.key === "classrooms") {
        payload.code ||= `R${Date.now() % 100000}`;
        payload.type ||= "normal";
        payload.capacity = Number(draft.capacity || 30);
      }
      if (active.key === "groups") {
        payload.code ||= `G${Date.now() % 100000}`;
        payload.program_id = Number(draft.program_id || 1);
        payload.entry_year = Number(draft.entry_year || 1403);
        payload.population = Number(draft.population || 30);
      }
      return api.create(active.resource, payload);
    },
    onSuccess: async () => {
      setDraft({});
      await queryClient.invalidateQueries({ queryKey: [active.resource] });
    }
  });

  const fields = (() => {
    switch (active.key) {
      case "courses":
        return [
          { key: "code", label: "کد درس", type: "text" },
          { key: "name", label: "نام درس", type: "text" },
          { key: "department", label: "گروه آموزشی", type: "text" },
          { key: "degree_level", label: "مقطع درس", type: "text" },
          { key: "course_type", label: "نوع درس", type: "select", options: ["", "تخصصی", "اصلی", "پایه", "اختیاری", "عمومی", "جبرانی", "مهارتی"] },
          { key: "units", label: "واحد", type: "number" },
          { key: "units_practical", label: "واحد عملی", type: "number" },
          { key: "required_room_type", label: "نوع کلاس", type: "select", options: roomTypes },
        ];
      case "classrooms":
        return [
          { key: "name", label: "شماره کلاس", type: "text" },
          { key: "capacity", label: "ظرفیت", type: "number" },
          { key: "type", label: "نوع", type: "select", options: roomTypes },
          { key: "building", label: "ساختمان", type: "text" },
        ];
      case "groups":
        return [
          { key: "name", label: "نام گروه", type: "text" },
          { key: "program_id", label: "شناسه رشته", type: "number" },
          { key: "entry_year", label: "سال ورود", type: "number" },
          { key: "population", label: "جمعیت", type: "number" },
        ];
      case "faculties":
        return [{ key: "name", label: "نام دانشکده", type: "text" },
                { key: "code", label: "کد", type: "text" }];
      default:
        return [
          { key: "name", label: "نام رشته", type: "text" },
          { key: "code", label: "کد", type: "text" },
          { key: "faculty_id", label: "شناسه دانشکده", type: "number" },
          { key: "degree", label: "مقطع", type: "select", options: degrees },
        ];
    }
  })();

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">دروس و منابع پایه</h1>
          <p className="text-sm text-base-content/60">
            استادان، دروس قابل تدریس آن‌ها و ساعت حضورشان در صفحهٔ
            <Link className="link link-primary mx-1" to="/teachers">اساتید</Link>
            مدیریت می‌شود.
          </p>
        </div>
      </div>

      <div role="tablist" className="tabs tabs-boxed flex-wrap">
        {tabs.map((item) => (
          <button key={item.key} role="tab"
                  className={`tab ${tab === item.key ? "tab-active" : ""}`}
                  onClick={() => { setTab(item.key); setDraft({}); setSearch(""); setShown(PAGE); }}>
            {item.label}
          </button>
        ))}
      </div>

      {canEditTab && (
        <form
          className="card bg-base-100 shadow p-4 flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (draft.name) create.mutate();
          }}
        >
          {fields.map((field) => (
            <label key={field.key} className="form-control w-40">
              <span className="label-text mb-1">{field.label}</span>
              {field.type === "select" ? (
                <select className="select select-bordered select-sm"
                        value={draft[field.key] ?? ""}
                        onChange={(e) => setDraft({ ...draft, [field.key]: e.target.value })}>
                  <option value="">—</option>
                  {field.options!.map((option) => (
                    <option key={option} value={option}>{labels[option] ?? ENUM_LABELS[option] ?? option}</option>
                  ))}
                </select>
              ) : (
                <input type={field.type} className="input input-bordered input-sm"
                       value={draft[field.key] ?? ""}
                       onChange={(e) => setDraft({ ...draft, [field.key]: e.target.value })} />
              )}
            </label>
          ))}
          <button type="submit" className="btn btn-primary btn-sm"
                  disabled={create.isPending || !draft.name}>
            افزودن
          </button>
          {tab === "courses" && (
            <>
              <input
                ref={fileRef}
                type="file"
                accept=".xlsx,.xlsm"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) uploadExcel.mutate(file);
                  e.target.value = "";
                }}
              />
              <button
                type="button"
                className="btn btn-outline btn-sm"
                disabled={uploadExcel.isPending}
                onClick={() => fileRef.current?.click()}
              >
                {uploadExcel.isPending ? "در حال ورود اکسل…" : "ورود گروهی از فایل اکسل (گلستان)"}
              </button>
            </>
          )}
          {create.isError && <span className="text-error text-sm">{(create.error as Error).message}</span>}
        </form>
      )}

      {importMsg && (
        <div className={`alert py-2 text-sm ${uploadExcel.isError ? "alert-error" : "alert-success"}`}>
          <span>{importMsg}</span>
          <button className="btn btn-ghost btn-xs" onClick={() => setImportMsg(null)}>×</button>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <input
            className="input input-bordered input-sm w-64"
            placeholder={`جستجو در ${active.label}…`}
            value={search}
            onChange={(e) => { setSearch(e.target.value); setShown(PAGE); }}
          />
          {tab === "courses" && departments.length > 0 && (
            <select
              className="select select-bordered select-sm"
              value={deptFilter}
              onChange={(e) => { setDeptFilter(e.target.value); setShown(PAGE); }}
            >
              <option value="">همهٔ گروه‌های آموزشی ({fa(departments.length)})</option>
              {departments.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          )}
          {tab === "courses" && degreesList.length > 0 && (
            <select
              className="select select-bordered select-sm"
              value={degreeFilter}
              onChange={(e) => { setDegreeFilter(e.target.value); setShown(PAGE); }}
            >
              <option value="">همهٔ مقاطع</option>
              {degreesList.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          )}
        </div>
        <span className="text-xs text-base-content/60">
          {fa(visibleItems.length)} از {fa(filteredItems.length)} رکورد
        </span>
      </div>

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra table-sm">
          <thead>
            <tr>{active.columns.map((column) => <th key={column}>{headers[column] ?? column}</th>)}</tr>
          </thead>
          <tbody>
            {rows.isLoading && (
              <tr><td colSpan={active.columns.length} className="text-center py-8"><span className="loading loading-spinner loading-sm text-primary" /></td></tr>
            )}
            {visibleItems.map((row) => (
              <tr key={String(row.id)}>
                {active.columns.map((column) => {
                  const val = row[column];
                  if (column === "name") {
                    return <td key={column} className="font-bold text-sm text-base-content">{String(val ?? "—")}</td>;
                  }
                  if (column === "code") {
                    return (
                      <td key={column}>
                        <span className="badge badge-sm badge-outline font-semibold tabular-nums">
                          {fa(String(val ?? "—"))}
                        </span>
                      </td>
                    );
                  }
                  if (column === "units") {
                    return (
                      <td key={column}>
                        <span className="badge badge-sm badge-primary badge-soft font-semibold">
                          {fa(Number(val ?? 0))} واحد
                        </span>
                      </td>
                    );
                  }
                  if (column === "degree_level" && val) {
                    return (
                      <td key={column}>
                        <span className={`badge badge-sm font-semibold ${degreeBadgeClass(String(val))}`}>
                          {String(val)}
                        </span>
                      </td>
                    );
                  }
                  if (column === "is_active") {
                    const activeRow = val !== false;
                    return (
                      <td key={column}>
                        <span className={`badge badge-sm ${activeRow ? "badge-success badge-soft" : "badge-ghost"}`}>
                          {activeRow ? "فعال" : "غیرفعال"}
                        </span>
                      </td>
                    );
                  }
                  return (
                    <td key={column} className="text-sm">
                      {(['type', 'required_room_type'].includes(column) && labels[String(val)]) || display(column, val)}
                    </td>
                  );
                })}
              </tr>
            ))}
            {rows.isSuccess && visibleItems.length === 0 && (
              <tr><td colSpan={active.columns.length} className="text-center py-6 text-base-content/60">
                رکوردی وجود ندارد.
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
      {filteredItems.length > visibleItems.length && (
        <div className="text-center">
          <button className="btn btn-sm btn-outline" onClick={() => setShown((n) => n + PAGE)}>
            نمایش {fa(Math.min(PAGE, filteredItems.length - visibleItems.length))} رکورد بیشتر
          </button>
        </div>
      )}
    </section>
  );
}