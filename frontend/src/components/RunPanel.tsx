import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type RunStatus } from "../lib/api";
import { GOAL_LABELS, fa } from "../lib/format";
import { canPlan, useMe } from "../lib/roles";

export interface Preset {
  key: string;
  label: string;
  secondsPerLevel: number;
  totalSeconds: number;
  hint: string;
}

export const PRESETS: Preset[] = [
  { key: "fast", label: "سریع", secondsPerLevel: 20, totalSeconds: 150, hint: "برای آزمون سریع؛ چند سطح اثبات بهینه نمی‌شوند." },
  { key: "balanced", label: "متعادل", secondsPerLevel: 60, totalSeconds: 420, hint: "تعادل کیفیت و زمان؛ پیشنهاد برای استفادهٔ روزمره." },
  { key: "thorough", label: "دقیق", secondsPerLevel: 120, totalSeconds: 900, hint: "بیشترین زمان برای اثبات بهینگی سطوح." }
];

const LEVEL_ORDER = [
  "unassigned", "teacher_gap", "noon", "student_days",
  "slot_preference", "student_gap", "teacher_days", "assign_rooms"
];

interface Props {
  projectId: number;
  onCompleted?: (runId: string) => void;
  disabled?: boolean;
  disabledReason?: string;
}

/**
 * اجرای بهینه‌سازی با پیشرفت زنده. زمان‌بندی سطوح را نشان می‌دهد تا
 * کاربر بداند سامانه در کدام هدف کار می‌کند، نه یک نوار بی‌معنا.
 */
export function RunPanel({ projectId, onCompleted, disabled, disabledReason }: Props) {
  const me = useMe();
  //: برنامه‌ریزی حق مدیر برنامه‌ریزی است؛ کارشناسان فقط داده وارد می‌کنند.
  const allowed = canPlan(me);
  const blocked = Boolean(disabled) || !allowed;
  const reason = !allowed
    ? "فقط مدیر برنامه‌ریزی می‌تواند برنامه را اجرا کند؛ نقش شما فقط ورود اطلاعات است."
    : disabledReason;
  const [preset, setPreset] = useState<Preset>(PRESETS[1]);
  const [levelOrder,setLevelOrder] = useState(LEVEL_ORDER);
  const [runId, setRunId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const startedAt = useRef<number | null>(null);

  const start = useMutation({
    mutationFn: () =>
      api.startRun(projectId, {
        seconds_per_level: preset.secondsPerLevel,
        total_seconds: preset.totalSeconds
      }),
    onSuccess: (data) => {
      setLevelOrder(data.enabled_goals ? [...data.enabled_goals, 'assign_rooms'] : LEVEL_ORDER);
      setRunId(data.run_id);
      setError(null);
      setElapsed(0);
      startedAt.current = Date.now();
    },
    onError: (err: Error) => setError(err.message)
  });

  const status = useQuery({
    queryKey: ["runStatus", runId],
    queryFn: () => api.runStatus(runId!),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      if (query.state.status === "error") return false;
      const value = query.state.data as RunStatus | undefined;
      if (!value) return 700;
      return value.status === "completed" || value.status === "failed" ? false : 900;
    }
  });

  const finished = status.data?.status === "completed";
  const failed = status.data?.status === "failed" || status.isError;

  useEffect(() => {
    if (!runId || finished || failed) return;
    const timer = window.setInterval(() => {
      if (startedAt.current) setElapsed(Math.round((Date.now() - startedAt.current) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [runId, finished, failed]);

  useEffect(() => {
    if (status.isError && status.error instanceof Error) {
      setError(status.error.message);
    }
  }, [status.isError, status.error]);
  useEffect(() => {
    if (finished && runId && onCompleted) onCompleted(runId);
  }, [finished, runId, onCompleted]);

  const currentLevel = status.data?.level ?? status.data?.stage ?? "";
  const levelIndex = levelOrder.indexOf(currentLevel);

  return (
    <div className="card bg-base-100 shadow">
      <div className="card-body p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="card-title text-base">اجرای بهینه‌سازی</h2>
          <div role="tablist" className="tabs tabs-boxed tabs-sm">
            {PRESETS.map((item) => (
              <button
                key={item.key}
                role="tab"
                className={`tab ${preset.key === item.key ? "tab-active" : ""}`}
                onClick={() => setPreset(item)}
                title={item.hint}
                disabled={Boolean(runId) && !finished && status.data?.status !== "failed"}
              >
                {item.label}
              </button>
            ))}
          </div>
          <span className="text-xs text-base-content/60">{preset.hint}</span>
          <div className="flex-1" />
          <button
            className="btn btn-success btn-sm"
            onClick={() => start.mutate()}
            disabled={start.isPending || blocked || (Boolean(runId) && !finished && status.data?.status !== "failed")}
            title={reason}
          >
            {start.isPending || (runId && !finished && status.data?.status !== "failed")
              ? "در حال اجرا…"
              : "شروع برنامه‌ریزی"}
          </button>
        </div>

        {(reason && blocked) && <p className="text-xs text-error">{reason}</p>}
        {error && <p className="text-sm text-error">{error}</p>}

        {runId && (
          <div className="space-y-2">
            <div className="flex items-center gap-3">
              <progress
                className={`progress flex-1 ${status.data?.status === "failed" ? "progress-error" : "progress-primary"}`}
                value={Math.round((status.data?.progress ?? 0) * 100)}
                max={100}
              />
              <span className="text-xs text-base-content/60 w-24 text-left">
                {status.data?.status === "completed"
                  ? "پایان"
                  : status.data?.status === "failed"
                    ? "خطا"
                    : `${fa(elapsed)} ثانیه`}
              </span>
            </div>
            <div className="flex flex-wrap gap-1">
              {levelOrder.map((level, index) => {
                const done = status.data?.status === "completed" || index < levelIndex;
                const active = index === levelIndex && status.data?.status !== "completed" && status.data?.status !== "failed";
                return (
                  <span
                    key={level}
                    className={`badge badge-sm ${
                      active ? "badge-primary animate-pulse" : done ? "badge-success badge-outline" : "badge-ghost"
                    }`}
                  >
                    {GOAL_LABELS[level] ?? "تخصیص کلاس‌ها"}
                  </span>
                );
              })}
            </div>
            {status.data?.error && (
              <div className="alert alert-error alert-sm text-xs whitespace-pre-wrap">{status.data.error}</div>
            )}
            {status.data?.status === "completed" && (
              <p className="text-xs text-success">برنامه آماده است؛ تب «برنامه هفتگی» را ببینید.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}