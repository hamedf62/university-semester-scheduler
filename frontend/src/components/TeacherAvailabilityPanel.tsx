import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type AvailabilityWindow } from "../lib/api";
import { AvailabilityGrid } from "./AvailabilityGrid";

interface Props {
  projectId: number;
  teacherId: number | null;
}

const DAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];
//: ساعت شروع هر بازه؛ پایان بازهٔ i برابر شروع بازهٔ i+1 است.
const SLOT_START = ["8:00", "10:00", "12:00", "14:00", "16:00", "18:00"];
const SLOT_END = ["10:00", "12:00", "14:00", "16:00", "18:00", "20:00"];

export function TeacherAvailabilityPanel({ projectId, teacherId }: Props) {
  const [bulkText, setBulkText] = useState("");
  const [windows, setWindows] = useState<AvailabilityWindow[]>([]);
  const [status, setStatus] = useState<{ text: string; isError: boolean } | null>(null);
  const saveTimer = useRef<number | null>(null);

  const slots = useQuery({ queryKey: ["timeslots"], queryFn: api.timeslots });
  const availability = useQuery({
    queryKey: ["availability", teacherId, projectId],
    queryFn: () => api.availability(teacherId!, projectId),
    enabled: teacherId !== null
  });

  useEffect(() => {
    setWindows([]);
    setStatus(null);
    if (saveTimer.current) {
      window.clearTimeout(saveTimer.current);
      saveTimer.current = null;
    }
    return () => {
      if (saveTimer.current) {
        window.clearTimeout(saveTimer.current);
        saveTimer.current = null;
      }
    };
  }, [teacherId, projectId]);

  useEffect(() => {
    if (availability.data) setWindows(availability.data);
  }, [availability.data]);

  const save = useMutation({
    mutationFn: (payload: { tid: number; pid: number; next: AvailabilityWindow[] }) =>
      api.setAvailability(payload.tid, payload.pid, payload.next),
    onSuccess: () => setStatus({ text: "ذخیره شد", isError: false }),
    onError: (error: Error) => setStatus({ text: `خطا: ${error.message}`, isError: true })
  });

  const scheduleSave = (next: AvailabilityWindow[]) => {
    setWindows(next);
    if (saveTimer.current) window.clearTimeout(saveTimer.current);
    const tid = teacherId;
    const pid = projectId;
    saveTimer.current = window.setTimeout(() => {
      if (tid !== null) save.mutate({ tid, pid, next });
    }, 250);
  };

  const parseBulk = useMutation({
    mutationFn: () => api.parseAvailability(teacherId!, projectId, bulkText),
    onSuccess: (parsed) => {
      setWindows(parsed);
      setStatus({ text: `${parsed.length} پنجره ذخیره شد`, isError: false });
    },
    onError: (error: Error) => setStatus({ text: `خطا: ${error.message}`, isError: true })
  });

  const summary = useMemo(
    () =>
      windows
        .map(
          (w) =>
            `${DAYS[w.day_of_week]} ${SLOT_START[w.start_ordinal]}–${SLOT_END[w.end_ordinal]}`
        )
        .join("، "),
    [windows]
  );

  if (teacherId === null) return <p className="text-base-content/60">ابتدا یک استاد انتخاب کنید.</p>;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2">
        <label className="form-control flex-1 min-w-[18rem]">
          <span className="label-text mb-1">ورود سریع با متن</span>
          <input className="input input-bordered"
                 placeholder="یکشنبه‌ها ۱۲ تا ۲۰، دوشنبه‌ها ۱۸ تا ۲۰"
                 value={bulkText}
                 onChange={(e) => setBulkText(e.target.value)}
                 onKeyDown={(e) => { if (e.key === "Enter" && bulkText.trim()) parseBulk.mutate(); }} />
        </label>
        <button className="btn btn-primary" disabled={!bulkText.trim() || parseBulk.isPending}
                onClick={() => parseBulk.mutate()}>
          تبدیل و ذخیره
        </button>
      </div>

      {slots.data && <AvailabilityGrid slots={slots.data} windows={windows} onChange={scheduleSave} />}

      <div className="text-sm">
        <span className="text-base-content/60">پنجره‌های فعلی: </span>
        <span>{summary || "—"}</span>
      </div>
      {status && (
        <p className={`text-xs ${status.isError ? "text-error" : "text-success"}`}>{status.text}</p>
      )}
    </div>
  );
}
