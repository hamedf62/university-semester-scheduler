import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Term } from "../lib/api";
import { fa } from "../lib/format";
import { todayJalali } from "../lib/jalali";
import { JalaliDatePicker } from "../components/JalaliDatePicker";
import { GolestanSyncDialog } from "../components/GolestanSyncDialog";
import { canSyncGolestan, useMe } from "../lib/roles";

const SEMESTERS: { value: 1 | 2 | 3; label: string; defaultWeeks: number }[] = [
  { value: 1, label: "۱ — نیمسال اول (مهر)", defaultWeeks: 16 },
  { value: 2, label: "۲ — نیمسال دوم (بهمن)", defaultWeeks: 16 },
  { value: 3, label: "۳ — ترم تابستان", defaultWeeks: 8 },
];

const SEMESTER_NAME: Record<number, string> = {
  1: "نیمسال اول (مهر)",
  2: "نیمسال دوم (بهمن)",
  3: "ترم تابستان",
};

export function TermsPage() {
  const me = useMe();
  const queryClient = useQueryClient();
  const defaultYear = useMemo(() => Number(todayJalali().split("/")[0]) || 1405, []);

  const [year, setYear] = useState<number>(defaultYear);
  const [semester, setSemester] = useState<1 | 2 | 3>(1);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [totalWeeks, setTotalWeeks] = useState(16);
  const [error, setError] = useState<string | null>(null);
  const [showGolestan, setShowGolestan] = useState(false);

  const generatedCode = `${year}${semester}`;

  const terms = useQuery({ queryKey: ["terms"], queryFn: api.terms });

  const termCode = useMemo(() => {
    return generatedCode || terms.data?.[0]?.code || "";
  }, [generatedCode, terms.data]);

  const save = useMutation({
    mutationFn: () =>
      api.createTerm({
        code: generatedCode,
        year,
        semester,
        start_date_jalali: startDate,
        end_date_jalali: endDate,
        total_weeks: totalWeeks,
        is_active: true,
      }),
    onSuccess: async () => {
      setStartDate("");
      setEndDate("");
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["terms"] });
    },
    onError: (err: Error) => setError(err.message),
  });

  const submit = () => {
    if (!year || year < 1390 || year > 1500) return setError("سال تحصیلی شمسی معتبر نیست (مثلاً ۱۴۰۵).");
    if (!startDate) return setError("تاریخ شروع را انتخاب کنید.");
    if (!endDate) return setError("تاریخ پایان را انتخاب کنید.");
    save.mutate();
  };

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">نیمسال‌های تحصیلی</h1>
          <p className="text-sm text-base-content/60">
            هر سال تحصیلی ۳ ترم دارد: ۱ (مهر)، ۲ (بهمن) و ۳ (تابستان). کد ترم از ترکیب سال شمسی و شماره ترم ساخته می‌شود (مثلاً {fa("14051")} یا {fa("14062")}).
          </p>
        </div>
        {canSyncGolestan(me) && (
          <button className="btn btn-outline btn-sm" onClick={() => setShowGolestan(true)}>
            دریافت داده از گلستان
          </button>
        )}
      </div>

      <div className="card bg-base-100 shadow p-6 grid gap-4 md:grid-cols-3">
        <label className="form-control">
          <span className="label-text mb-1 font-medium">سال تحصیلی (شمسی)</span>
          <input
            type="number"
            min={1390}
            max={1500}
            className="input input-bordered"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          />
        </label>

        <label className="form-control">
          <span className="label-text mb-1 font-medium">شماره ترم</span>
          <select
            className="select select-bordered"
            value={semester}
            onChange={(e) => {
              const s = Number(e.target.value) as 1 | 2 | 3;
              setSemester(s);
              setTotalWeeks(SEMESTERS.find((x) => x.value === s)?.defaultWeeks ?? 16);
            }}
          >
            {SEMESTERS.map((s) => (
              <option key={s.value} value={s.value}>{s.label}</option>
            ))}
          </select>
        </label>

        <label className="form-control">
          <span className="label-text mb-1 font-medium">تعداد هفته</span>
          <input
            type="number"
            min={1}
            max={30}
            className="input input-bordered"
            value={totalWeeks}
            onChange={(e) => setTotalWeeks(Number(e.target.value))}
          />
        </label>

        <JalaliDatePicker label="تاریخ شروع" required value={startDate} onChange={(v) => setStartDate(v ?? "")} />
        <JalaliDatePicker label="تاریخ پایان" required value={endDate} onChange={(v) => setEndDate(v ?? "")} />

        <div className="flex flex-col justify-end">
          <div className="rounded-lg border border-base-300 bg-base-200/50 px-3 py-2 text-sm flex items-center justify-between">
            <span className="text-base-content/70">کد ترم تولیدشده:</span>
            <span className="badge badge-primary badge-lg font-bold tabular-nums">{fa(generatedCode)}</span>
          </div>
        </div>

        <div className="md:col-span-3 flex items-center gap-3">
          <button className="btn btn-primary" onClick={submit} disabled={save.isPending}>
            {save.isPending ? "در حال ذخیره…" : "ثبت نیمسال"}
          </button>
          {error && <span className="text-error text-sm">{error}</span>}
        </div>
      </div>

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra">
          <thead>
            <tr>
              <th>کد ترم</th>
              <th>سال</th>
              <th>نیمسال</th>
              <th>شروع (شمسی)</th>
              <th>پایان (شمسی)</th>
              <th>هفته</th>
              <th>وضعیت</th>
            </tr>
          </thead>
          <tbody>
            {(terms.data ?? []).map((term: Term) => (
              <tr key={term.id}>
                <td>
                  <span className="badge badge-outline font-bold tabular-nums">{fa(term.code)}</span>
                </td>
                <td className="tabular-nums">{fa(term.year)}</td>
                <td>{term.semester_label ?? SEMESTER_NAME[term.semester] ?? `ترم ${fa(term.semester)}`}</td>
                <td className="tabular-nums">{fa(term.start_date_jalali)}</td>
                <td className="tabular-nums">{fa(term.end_date_jalali)}</td>
                <td className="tabular-nums">{fa(term.total_weeks)}</td>
                <td>
                  <span className={`badge badge-sm ${term.is_active ? "badge-success badge-soft" : "badge-ghost"}`}>
                    {term.is_active ? "فعال" : "غیرفعال"}
                  </span>
                </td>
              </tr>
            ))}
            {terms.isSuccess && (terms.data ?? []).length === 0 && (
              <tr>
                <td colSpan={7} className="text-center py-6 text-base-content/60">
                  هنوز نیمسالی ثبت نشده است.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <GolestanSyncDialog
        open={showGolestan}
        onClose={() => setShowGolestan(false)}
        term={termCode}
        onApplied={async () => {
          await queryClient.invalidateQueries({ queryKey: ["terms"] });
        }}
      />
    </section>
  );
}
