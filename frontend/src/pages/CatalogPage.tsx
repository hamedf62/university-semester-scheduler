import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { TeacherAvailabilityPanel } from "../components/TeacherAvailabilityPanel";

type Tab = "courses" | "classrooms" | "teachers" | "groups" | "faculties" | "programs";

const tabs: { key: Tab; label: string; resource: string; columns: string[] }[] = [
  { key: "courses", label: "دروس", resource: "courses",
    columns: ["code", "name", "units", "units_practical", "required_room_type"] },
  { key: "classrooms", label: "کلاس‌ها", resource: "classrooms",
    columns: ["code", "name", "capacity", "type", "building"] },
  { key: "teachers", label: "اساتید", resource: "teachers",
    columns: ["code", "name", "max_sessions_per_week"] },
  { key: "groups", label: "گروه‌های دانشجویی", resource: "groups",
    columns: ["code", "name", "population", "current_semester"] },
  { key: "faculties", label: "دانشکده‌ها", resource: "faculties", columns: ["code", "name"] },
  { key: "programs", label: "رشته‌ها", resource: "programs",
    columns: ["code", "name", "degree"] },
];

const headers: Record<string, string> = {
  code: "کد", name: "نام", degree: "مقطع", units: "واحد", units_practical: "واحد عملی",
  required_room_type: "نوع کلاس", capacity: "ظرفیت", type: "نوع", building: "ساختمان",
  max_sessions_per_week: "سقف جلسه", population: "جمعیت", current_semester: "ترم جاری"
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

const roomTypes = Object.keys(ROOM_TYPE_LABELS);
const degrees = Object.keys(DEGREE_LABELS);
const ENUM_LABELS: Record<string, string> = { ...ROOM_TYPE_LABELS, ...DEGREE_LABELS };

function display(column: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  const text = String(value);
  return ENUM_LABELS[text] ?? text;
}

export function CatalogPage() {
  const [tab, setTab] = useState<Tab>("courses");
  const [projectId, setProjectId] = useState(1);
  const [teacherId, setTeacherId] = useState<number | null>(null);
  const active = tabs.find((item) => item.key === tab)!;

  const queryClient = useQueryClient();
  const rows = useQuery({
    queryKey: [active.resource],
    queryFn: () => api.list<Record<string, unknown>>(active.resource, { size: 500 })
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
      if (active.key === "teachers") payload.code ||= `T${Date.now() % 100000}`;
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
          { key: "name", label: "نام درس", type: "text" },
          { key: "units", label: "واحد", type: "number" },
          { key: "required_room_type", label: "نوع کلاس", type: "select", options: roomTypes },
        ];
      case "classrooms":
        return [
          { key: "name", label: "شماره کلاس", type: "text" },
          { key: "capacity", label: "ظرفیت", type: "number" },
          { key: "type", label: "نوع", type: "select", options: roomTypes },
          { key: "building", label: "ساختمان", type: "text" },
        ];
      case "teachers":
        return [
          { key: "name", label: "نام کامل", type: "text" },
          { key: "max_sessions_per_week", label: "سقف جلسه هفتگی", type: "number" },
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
      <h1 className="text-2xl font-bold">منابع پایه</h1>
      <div role="tablist" className="tabs tabs-boxed flex-wrap">
        {tabs.map((item) => (
          <button key={item.key} role="tab"
                  className={`tab ${tab === item.key ? "tab-active" : ""}`}
                  onClick={() => { setTab(item.key); setDraft({}); }}>
            {item.label}
          </button>
        ))}
      </div>

      <div className="card bg-base-100 shadow p-4 flex flex-wrap items-end gap-3">
        {fields.map((field) => (
          <label key={field.key} className="form-control w-44">
            <span className="label-text mb-1">{field.label}</span>
            {field.type === "select" ? (
              <select className="select select-bordered select-sm"
                      value={draft[field.key] ?? ""}
                      onChange={(e) => setDraft({ ...draft, [field.key]: e.target.value })}>
                <option value="">—</option>
                {field.options!.map((option) => (
                  <option key={option} value={option}>{ENUM_LABELS[option] ?? option}</option>
                ))}
              </select>
            ) : (
              <input type={field.type} className="input input-bordered input-sm"
                     value={draft[field.key] ?? ""}
                     onChange={(e) => setDraft({ ...draft, [field.key]: e.target.value })} />
            )}
          </label>
        ))}
        <button className="btn btn-primary btn-sm" onClick={() => create.mutate()}
                disabled={create.isPending || !draft.name}>
          افزودن
        </button>
        {create.isError && <span className="text-error text-sm">{(create.error as Error).message}</span>}
      </div>

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra table-sm">
          <thead>
            <tr>{active.columns.map((column) => <th key={column}>{headers[column] ?? column}</th>)}</tr>
          </thead>
          <tbody>
            {(rows.data?.items ?? []).map((row) => (
              <tr key={String(row.id)}>
                {active.columns.map((column) => (
                  <td key={column}>{display(column, row[column])}</td>
                ))}
              </tr>
            ))}
            {rows.isSuccess && (rows.data?.items ?? []).length === 0 && (
              <tr><td colSpan={active.columns.length} className="text-center py-6 text-base-content/60">
                رکوردی وجود ندارد.
              </td></tr>
            )}
          </tbody>
        </table>
      </div>

      {tab === "teachers" && (
        <div className="card bg-base-100 shadow p-6 space-y-4">
          <h2 className="text-lg font-bold">پنجره‌های دسترسی استاد</h2>
          <div className="flex gap-3 items-end">
            <label className="form-control w-40">
              <span className="label-text mb-1">شناسه پروژه</span>
              <input type="number" className="input input-bordered input-sm" value={projectId}
                     onChange={(e) => setProjectId(Number(e.target.value))} />
            </label>
            <label className="form-control w-56">
              <span className="label-text mb-1">استاد</span>
              <select className="select select-bordered select-sm" value={teacherId ?? ""}
                      onChange={(e) => setTeacherId(e.target.value ? Number(e.target.value) : null)}>
                <option value="">انتخاب کنید</option>
                {(rows.data?.items ?? []).map((teacher) => (
                  <option key={String(teacher.id)} value={String(teacher.id)}>
                    {String(teacher.name)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {teacherId !== null && (
            <TeacherAvailabilityPanel projectId={projectId} teacherId={teacherId} />
          )}
        </div>
      )}
    </section>
  );
}
