import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api, type GolestanJob, type GolestanSync, type GolestanSyncRequest
} from "../lib/api";
import { fa } from "../lib/format";
import { canSyncGolestan, useMe } from "../lib/roles";

/**
 * دیالوگ مشترک «دریافت از گلستان» برای صفحهٔ اساتید و صفحهٔ نیمسال‌ها.
 *
 * دو گام دارد: پیش‌نمایش (هیچ نوشتنی) و اعمال. گزارش ۱۱۳۱ کامل چند دقیقه
 * طول می‌کشد، پس کار در پس‌زمینه اجرا می‌شود و هر ۳ ثانیه وضعیتش خوانده
 * می‌شود. `term` (کد ترم گلستان) برای گزارش ۱۲۴۸ لازم است.
 *
 * فقط «مدیر سامانه» می‌تواند دیالوگ را ببیند/اجرا کند؛ بک‌اند هم ۴۰۳ می‌دهد.
 */
export function GolestanSyncDialog({
  open, onClose, term = "", onApplied
}: {
  open: boolean;
  onClose: () => void;
  term?: string;
  onApplied?: () => void | Promise<void>;
}) {
  const me = useMe();
  const allowed = canSyncGolestan(me);
  const queryClient = useQueryClient();
  const ref = useRef<HTMLDialogElement>(null);

  const [catalog, setCatalog] = useState(true);
  const [termCode, setTermCode] = useState(term);
  const [faculty, setFaculty] = useState("");
  const [department, setDepartment] = useState("");
  //: شناسهٔ کار جاری؛ query با همین کلید هر ۳ ثانیه وضعیت را می‌خواند.
  const [jobId, setJobId] = useState<string | null>(null);
  //: آخرین وضعیت دیده‌شده (پاسخ POST یا نتیجهٔ polling) برای نمایش پیشرفت.
  const [live, setLive] = useState<GolestanJob | null>(null);
  const [outcome, setOutcome] = useState<GolestanSync | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  //: جلوگیری از اعمالِ دوبارهٔ onApplied وقتی polling همان ردیف را تکرار می‌کند.
  const settled = useRef<string | null>(null);

  const status = useQuery({
    queryKey: ["golestan-status"],
    queryFn: api.golestanStatus,
    enabled: open && allowed
  });

  const jobQuery = useQuery({
    queryKey: ["golestan-job", jobId],
    queryFn: () => api.golestanJob(jobId!),
    enabled: open && jobId !== null,
    refetchInterval: (query) => {
      if (query.state.status === "error") return false;
      const state = query.state.data?.status;
      return state === "queued" || state === "running" ? 3000 : false;
    }
  });

  useEffect(() => {
    if (jobQuery.isError && jobQuery.error instanceof Error) {
      setError(jobQuery.error.message);
    }
  }, [jobQuery.isError, jobQuery.error]);

  // باز/بسته کردن dialog واقعی مرورگر هم‌زمان با prop.
  // در jsdom (آزمون‌ها) `showModal` وجود ندارد؛ نبودش نباید صفحه را بشکند.
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (open && !node.open) {
      if (typeof node.showModal === "function") node.showModal();
      else node.setAttribute("open", "");
    }
    if (!open && node.open && typeof node.close === "function") node.close();
  }, [open]);

  // شروع از حالت تمیز هر بار که دیالوگ باز می‌شود.
  useEffect(() => {
    if (!open) return;
    setJobId(null);
    setLive(null);
    setOutcome(null);
    setError(null);
    settled.current = null;
    setTermCode(term);
  }, [open, term]);

  // فیلترها پیش‌نمایش قبلی را بی‌اعتبار می‌کنند: عددهای نمایش‌داده‌شده به
  // دریافت دیگری تعلق داشتند و دکمهٔ «اعمال» نباید با آن‌ها فعال بماند.
  const resetPreview = () => {
    setOutcome(null);
    setError(null);
  };

  const settle = (data: GolestanJob | GolestanSync) => {
    const jobData = data as GolestanJob;
    setLive(jobData);
    setOutcome(data);
    if (data.mode !== "apply" || settled.current === jobData.job_id) return;
    settled.current = jobData.job_id ?? null;
    void queryClient.invalidateQueries({ queryKey: ["teachers-overview"] });
    void queryClient.invalidateQueries({ queryKey: ["teachers"] });
    void queryClient.invalidateQueries({ queryKey: ["courses"] });
    void queryClient.invalidateQueries({ queryKey: ["classrooms"] });
    void onApplied?.();
  };

  useEffect(() => {
    const data = jobQuery.data;
    if (!data) return;
    setLive(data);
    if (data.status === "done") settle(data);
    if (data.status === "failed") setError(data.message || "همگام‌سازی ناموفق بود.");
  }, [jobQuery.data]);

  const run = async (apply: boolean) => {
    if (!allowed) return;
    setStarting(true);
    setError(null);
    if (apply) setOutcome(null);
    const body: GolestanSyncRequest = {
      apply,
      catalog,
      term: termCode.trim() || undefined,
      faculty: faculty.trim() || undefined,
      department: department.trim() || undefined
    };
    try {
      const data = await api.syncGolestan(body);
      if ("job_id" in data && data.job_id) {
        setLive(data);
        // کار تمام‌شده را مستقیم نشان بده؛ وگرنه polling با شناسه شروع می‌شود.
        if (data.status === "done") settle(data);
        else setJobId(data.job_id);
      } else {
        // بک‌اند ممکن است مستقیم پاسخ دهد (اگر کار پس‌زمینه خاموش باشد).
        settle(data);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setStarting(false);
    }
  };

  const running = starting || live?.status === "queued" || live?.status === "running";
  const applied = outcome?.mode === "apply";
  const canApply = !!outcome && !applied && !running &&
    ((outcome.plan?.creates ?? 0) + (outcome.plan?.updates ?? 0) +
      (outcome.plan?.deactivations ?? 0) +
      (outcome.catalog_plan?.courses_creates ?? 0) + (outcome.catalog_plan?.courses_updates ?? 0) +
      (outcome.catalog_plan?.rooms_creates ?? 0) + (outcome.catalog_plan?.rooms_updates ?? 0)) > 0;

  return (
    <dialog
      ref={ref}
      className="modal"
      onClose={onClose}
      onCancel={(event) => { event.preventDefault(); if (!running) onClose(); }}
    >
      <div className="modal-box max-w-3xl">
        <h3 className="text-lg font-bold">دریافت داده از گلستان</h3>
        <p className="mb-3 text-xs text-base-content/60">
          گزارش ۱۱۳۱ (اساتید) و در صورت انتخاب، گزارش ۱۲۴۸ (دروس و کلاس‌ها) خوانده می‌شود.
          اول پیش‌نمایش بگیرید؛ در پیش‌نمایش هیچ چیز نوشته نمی‌شود. هیچ استادی حذف نمی‌شود،
          سقف هفتگی دست نمی‌خورد و اساتیدِ نیامده در دریافتِ کامل فقط غیرفعال می‌شوند.
        </p>

        <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
          <span className={`badge badge-sm ${status.data?.configured ? "badge-success" : "badge-warning"}`}>
            {status.data?.configured ? "تنظیم‌شده" : "تنظیم نشده"}
          </span>
          <span className="font-mono text-base-content/60" dir="ltr">{status.data?.url ?? "…"}</span>
          <span className="text-base-content/60">
            اساتید فعلی: {fa(status.data?.teachers_in_database ?? 0)}
          </span>
        </div>

        {status.data && !status.data.configured && (
          <div className="alert alert-warning alert-soft py-2 text-sm">
            <span>{status.data.hint || "اتصال گلستان تنظیم نشده است."}</span>
          </div>
        )}

        <div className="grid gap-3 md:grid-cols-3">
          <label className="form-control">
            <span className="label-text mb-1 text-xs">کد ترم گلستان (برای دروس)</span>
            <input
              className="input input-bordered input-sm"
              dir="ltr"
              value={termCode}
              onChange={(event) => { setTermCode(event.target.value); resetPreview(); }}
              placeholder={term || "جدیدترین نیمسال"}
              title="کد ترم سامانه (۱۴۰۵-۱) یا کد گلستان (4051)؛ هر دو پذیرفته است"
            />
          </label>
          <label className="form-control">
            <span className="label-text mb-1 text-xs">دانشکده (اختیاری)</span>
            <input
              className="input input-bordered input-sm"
              value={faculty}
              onChange={(event) => { setFaculty(event.target.value); resetPreview(); }}
              placeholder="همهٔ دانشکده‌ها"
            />
          </label>
          <label className="form-control">
            <span className="label-text mb-1 text-xs">گروه آموزشی (اختیاری)</span>
            <input
              className="input input-bordered input-sm"
              value={department}
              onChange={(event) => { setDepartment(event.target.value); resetPreview(); }}
              placeholder="همهٔ گروه‌ها"
            />
          </label>
        </div>

        <label className="mt-3 flex cursor-pointer items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="checkbox checkbox-sm"
            checked={catalog}
            onChange={(event) => { setCatalog(event.target.checked); resetPreview(); }}
          />
          کاتالوگ دروس و کلاس‌ها هم از گزارش ۱۲۴۸ به‌روز شود
        </label>
        {(faculty.trim() || department.trim()) && (
          <p className="mt-1 text-xs text-warning">
            با فیلتر، فقط اساتیدِ همان دانشکده/گروه به‌روز می‌شوند و هیچ استادی غیرفعال نمی‌شود.
          </p>
        )}

        {error && (
          <div className="alert alert-error alert-soft mt-3 py-2 text-sm"><span>{error}</span></div>
        )}

        {running && (
          <div className="mt-3 space-y-1">
            <progress className="progress progress-primary w-full" value={(live?.progress ?? 0) * 100} max={100} />
            <p className="text-xs text-base-content/70">
              {live?.message || "در حال شروع…"}
              {live?.fetched ? ` (${fa(live.fetched)} ردیف)` : ""}
            </p>
          </div>
        )}

        {outcome && (
          <SyncOutcome outcome={outcome} applied={applied} />
        )}

        <div className="modal-action">
          <button className="btn btn-ghost btn-sm" onClick={onClose} disabled={running}>بستن</button>
          <button
            className="btn btn-outline btn-sm"
            onClick={() => run(false)}
            disabled={running || !status.data?.configured}
          >
            {running && !outcome ? "در حال دریافت…" : "پیش‌نمایش"}
          </button>
          <button
            className="btn btn-primary btn-sm"
            onClick={() => run(true)}
            disabled={!canApply}
          >
            {applied ? "اعمال شد" : "اعمال روی پایگاه‌داده"}
          </button>
        </div>
      </div>
      <form method="dialog" className="modal-backdrop"><button>بستن</button></form>
    </dialog>
  );
}

function SyncOutcome({ outcome, applied }: { outcome: GolestanSync; applied: boolean }) {
  const plan = outcome.plan;
  const result = outcome.result;
  const catalogPlan = outcome.catalog_plan;
  const catalogResult = outcome.catalog_result;
  const lines = [...outcome.conflicts, ...outcome.skipped,
    ...(outcome.accounts?.conflicts ?? [])];

  return (
    <div className="mt-3 space-y-2">
      {plan && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
          <MiniStat label="دریافت‌شده" value={plan.sources} />
          <MiniStat label="جدید" value={plan.creates} />
          <MiniStat label="تغییر" value={plan.updates} />
          <MiniStat label="بی‌تغییر" value={plan.unchanged} />
          <MiniStat label="غیرفعال" value={plan.deactivations ?? 0} tone="warning" />
        </div>
      )}

      {catalogPlan && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <MiniStat label="درس جدید" value={catalogPlan.courses_creates} />
          <MiniStat label="درس تغییر" value={catalogPlan.courses_updates} />
          <MiniStat label="کلاس جدید" value={catalogPlan.rooms_creates} />
          <MiniStat label="کلاس تغییر" value={catalogPlan.rooms_updates} />
        </div>
      )}

      {applied && result && (
        <p className="text-sm">
          اعمال شد: {fa(result.created)} ثبت، {fa(result.updated)} به‌روزرسانی،
          {" "}{fa(result.deactivated ?? 0)} غیرفعال
          {result.skipped > 0 && `، ${fa(result.skipped)} رد‌شده`}.
          {outcome.accounts && ` ${fa(outcome.accounts.created)} حساب ورود جدید (رمز اولیه: کد ملی).`}
          {catalogResult && ` کاتالوگ: ${fa(catalogResult.courses_created)} درس و ` +
            `${fa(catalogResult.rooms_created)} کلاس جدید.`}
        </p>
      )}

      {applied && (result?.deactivated_names?.length ?? 0) > 0 && (
        <details className="rounded-box border border-base-300 p-2 text-xs">
          <summary className="cursor-pointer text-warning">
            {fa(result!.deactivated_names!.length)} استاد غیرفعال شد (در گلستان نیامده‌اند)
          </summary>
          <div className="mt-1 max-h-32 overflow-y-auto">
            {result!.deactivated_names!.map((name) => <p key={name}>- {name}</p>)}
          </div>
        </details>
      )}

      {lines.length > 0 && (
        <div className="max-h-40 overflow-y-auto rounded-box border border-base-300 p-2 text-xs">
          {lines.map((line) => <p key={line} className="text-warning">! {line}</p>)}
        </div>
      )}
    </div>
  );
}

function MiniStat({
  label, value, tone = "default"
}: { label: string; value: number; tone?: "default" | "warning" }) {
  return (
    <div className="rounded-box bg-base-200 px-3 py-2">
      <div className="text-[11px] text-base-content/60">{label}</div>
      <div className={`text-lg font-bold ${tone === "warning" ? "text-warning" : ""}`}>{fa(value)}</div>
    </div>
  );
}
