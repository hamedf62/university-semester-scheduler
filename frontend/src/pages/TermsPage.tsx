import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Term, type TermInput } from "../lib/api";
import { JalaliDatePicker } from "../components/JalaliDatePicker";
import { GolestanSyncDialog } from "../components/GolestanSyncDialog";
import { canSyncGolestan, useMe } from "../lib/roles";

const empty = (): TermInput => ({
  code: "", start_date_jalali: "", end_date_jalali: "", total_weeks: 16, is_active: true
});

export function TermsPage() {
  const me = useMe();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<TermInput>(empty());
  const [error, setError] = useState<string | null>(null);
  const [showGolestan, setShowGolestan] = useState(false);

  const terms = useQuery({ queryKey: ["terms"], queryFn: api.terms });

  /**
   * کد ترم گلستان برای گزارش ۱۲۴۸: ترمی که در فرم نوشته شده، وگرنه
   * جدیدترین نیمسال ثبت‌شده. گزارش ۱۲۴۸ همیشه برای یک ترم است و بدون
   * کد ترم، کاتالوگ هم‌گام نمی‌شود.
   */
  const termCode = useMemo(() => {
    const typed = form.code.trim();
    if (typed) return typed;
    return terms.data?.[0]?.code ?? "";
  }, [form.code, terms.data]);

  const save = useMutation({
    mutationFn: () => api.createTerm(form),
    onSuccess: async () => {
      setForm(empty());
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["terms"] });
    },
    onError: (err: Error) => setError(err.message)
  });

  const submit = () => {
    if (!form.code.trim()) return setError("کد نیمسال الزامی است (مثال: 1404-1).");
    if (!form.start_date_jalali) return setError("تاریخ شروع را انتخاب کنید.");
    if (!form.end_date_jalali) return setError("تاریخ پایان را انتخاب کنید.");
    save.mutate();
  };

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">نیمسال‌های تحصیلی</h1>
          <p className="text-sm text-base-content/60">
            پیش از تعریف ترم، اساتید و کاتالوگ دروس/کلاس‌ها را از گلستان بگیرید تا
            انتخاب دروس قابل ارائه و برنامه‌ریزی روی دادهٔ کامل انجام شود.
          </p>
        </div>
        {canSyncGolestan(me) && (
          <button className="btn btn-outline btn-sm" onClick={() => setShowGolestan(true)}>
            دریافت داده از گلستان
          </button>
        )}
      </div>

      <div className="card bg-base-100 shadow p-6 grid gap-4 md:grid-cols-2">
        <label className="form-control">
          <span className="label-text mb-1">کد نیمسال</span>
          <input className="input input-bordered" placeholder="1404-1" value={form.code}
                 onChange={(e) => setForm({ ...form, code: e.target.value })} />
        </label>
        <label className="form-control">
          <span className="label-text mb-1">تعداد هفته</span>
          <input type="number" className="input input-bordered" value={form.total_weeks}
                 onChange={(e) => setForm({ ...form, total_weeks: Number(e.target.value) })} />
        </label>
        <JalaliDatePicker label="تاریخ شروع" required value={form.start_date_jalali}
          onChange={(v) => setForm({ ...form, start_date_jalali: v ?? "" })} />
        <JalaliDatePicker label="تاریخ پایان" required value={form.end_date_jalali}
          onChange={(v) => setForm({ ...form, end_date_jalali: v ?? "" })} />
        <div className="md:col-span-2 flex items-center gap-3">
          <button className="btn btn-primary" onClick={submit} disabled={save.isPending}>
            {save.isPending ? "در حال ذخیره…" : "ثبت نیمسال"}
          </button>
          {error && <span className="text-error">{error}</span>}
        </div>
      </div>

      <div className="overflow-x-auto card bg-base-100 shadow">
        <table className="table table-zebra">
          <thead>
            <tr><th>کد</th><th>شروع (شمسی)</th><th>پایان (شمسی)</th><th>هفته</th><th>وضعیت</th></tr>
          </thead>
          <tbody>
            {(terms.data ?? []).map((term: Term) => (
              <tr key={term.id}>
                <td className="font-mono">{term.code}</td>
                <td>{term.start_date_jalali}</td>
                <td>{term.end_date_jalali}</td>
                <td>{term.total_weeks}</td>
                <td>{term.is_active ? "فعال" : "غیرفعال"}</td>
              </tr>
            ))}
            {terms.isSuccess && (terms.data ?? []).length === 0 && (
              <tr><td colSpan={5} className="text-center py-6 text-base-content/60">هنوز نیمسالی ثبت نشده است.</td></tr>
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
