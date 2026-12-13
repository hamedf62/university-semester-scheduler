import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { canEditContent, useMe } from "../lib/roles";
import { ProjectPicker } from "../components/ProjectPicker";
import { WeeklyPlanner } from "../components/WeeklyPlanner";
import { TeacherAvailabilityPanel } from "../components/TeacherAvailabilityPanel";

/** ثبت/اصلاح برنامهٔ حضور هفتگی. استاد فقط خودش؛ مدیر/کارشناس گروه اساتید رشتهٔ خود را می‌بینند. */
export function MyAvailabilityPage() {
  const me = useMe();
  const [projectId, setProjectId] = useState<number | null>(null);
  const [teacherId, setTeacherId] = useState<number | null>(null);
  const teachers = useQuery({ queryKey: ["manageable-teachers"], queryFn: api.manageableTeachers });

  useEffect(() => {
    if (teacherId === null && teachers.data?.length) {
      setTeacherId((teachers.data.find((t) => t.is_self) ?? teachers.data[0]).id);
    }
  }, [teachers.data, teacherId]);

  const onlySelf = !canEditContent(me);
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold">
            {onlySelf ? `${me?.display_name}، خوش آمدید 👋` : "برنامهٔ حضور اساتید"}
          </h1>
          {onlySelf && (
            <p className="text-sm text-base-content/60">
              بازه‌هایی از هفته را که در دانشگاه حضور دارید انتخاب کنید؛ تغییرات خودکار ذخیره می‌شود.
            </p>
          )}
        </div>
        <ProjectPicker value={projectId} onChange={setProjectId} />
        {!onlySelf && (
          <select aria-label="استاد" className="select select-bordered select-sm" value={teacherId ?? ""}
            onChange={(e) => setTeacherId(Number(e.target.value))}>
            {teachers.data?.map((t) => (
              <option key={t.id} value={t.id}>{t.name}{t.is_self ? " (من)" : ""}</option>
            ))}
          </select>
        )}
      </div>
      {teachers.data && teachers.data.length === 0 && (
        <div className="alert">استادی برای ویرایش در دسترس شما نیست. حساب شما باید به یک استاد متصل شود.</div>
      )}
      {onlySelf && projectId !== null && teacherId !== null && (
        <WeeklyPlanner projectId={projectId} teacherId={teacherId} />
      )}
      {!onlySelf && projectId !== null && teacherId !== null && (
        <div className="card bg-base-100 shadow p-4">
          <TeacherAvailabilityPanel projectId={projectId} teacherId={teacherId} />
        </div>
      )}
    </section>
  );
}
