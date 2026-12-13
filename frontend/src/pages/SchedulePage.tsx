import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { ProjectPicker } from "../components/ProjectPicker";
import { TimetableGrid } from "../components/TimetableGrid";

/** برنامهٔ هفتگی فقط‌خواندنی؛ محتوا طبق نقش در سرور فیلتر شده است. */
export function SchedulePage() {
  const [projectId, setProjectId] = useState<number | null>(null);
  const schedule = useQuery({
    queryKey: ["term-schedule", projectId],
    queryFn: () => api.termSchedule(projectId!),
    enabled: projectId !== null
  });
  return (
    <section className="space-y-4">
      <div className="flex items-center gap-4">
        <h1 className="text-2xl font-bold">برنامهٔ هفتگی</h1>
        <ProjectPicker value={projectId} onChange={setProjectId} />
      </div>
      {schedule.isError && <div className="alert alert-error">{(schedule.error as Error).message}</div>}
      {schedule.data && schedule.data.run_id === null && (
        <div className="alert">برای این ترم هنوز برنامه‌ای تولید نشده است.</div>
      )}
      {schedule.data && schedule.data.run_id !== null && (
        <div className="card bg-base-100 shadow p-4">
          <TimetableGrid rows={schedule.data.schedule} />
        </div>
      )}
    </section>
  );
}
