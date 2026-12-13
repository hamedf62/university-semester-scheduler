import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Course } from "../lib/api";
import { canEditContent, useMe } from "../lib/roles";
import { ProjectPicker } from "../components/ProjectPicker";
import { WeeklyPlanner } from "../components/WeeklyPlanner";
import { TeacherAvailabilityPanel } from "../components/TeacherAvailabilityPanel";
import { CourseTeacherDndBoard } from "../components/CourseTeacherDndBoard";

/** ثبت/اصلاح برنامهٔ حضور هفتگی. استاد فقط خودش؛ مدیر/کارشناس گروه اساتید رشتهٔ خود را می‌بینند. */
export function MyAvailabilityPage() {
  const qc = useQueryClient();
  const me = useMe();
  const [projectId, setProjectId] = useState<number | null>(null);
  const [teacherId, setTeacherId] = useState<number | null>(null);
  const teachers = useQuery({ queryKey: ["manageable-teachers"], queryFn: api.manageableTeachers });
  const onlySelf = !canEditContent(me);

  const courses = useQuery({
    queryKey: ["courses"],
    queryFn: () => api.list<Course>("courses", { size: 500 }),
    enabled: onlySelf
  });
  const myOverview = useQuery({
    queryKey: ["teachers-overview"],
    queryFn: () => api.teacherOverview(),
    enabled: onlySelf && projectId !== null
  });
  const assignCourse = useMutation({
    mutationFn: async ({ tid, cid, add }: { tid: number; cid: number; add: boolean }) => {
      const target = (myOverview.data ?? []).find((t) => t.id === tid);
      if (!target || !projectId) return;
      const next = add
        ? Array.from(new Set([...target.course_ids, cid]))
        : target.course_ids.filter((id) => id !== cid);
      await api.setTeacherCourses(tid, projectId, next);
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["teachers-overview"] });
    }
  });

  useEffect(() => {
    if (teacherId === null && teachers.data?.length) {
      setTeacherId((teachers.data.find((t) => t.is_self) ?? teachers.data[0]).id);
    }
  }, [teachers.data, teacherId]);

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
        <>
          <WeeklyPlanner projectId={projectId} teacherId={teacherId} />
          <div className="space-y-2 pt-2">
            <h2 className="text-lg font-bold">انتخاب دروس قابل تدریس من در ترم پیش‌رو (Drag & Drop)</h2>
            <CourseTeacherDndBoard
              courses={courses.data?.items ?? []}
              teachers={(myOverview.data ?? []).filter((t) => t.id === teacherId)}
              busy={assignCourse.isPending}
              onAssign={(tid, cid) => assignCourse.mutateAsync({ tid, cid, add: true })}
              onUnassign={(tid, cid) => assignCourse.mutateAsync({ tid, cid, add: false })}
            />
          </div>
        </>
      )}
      {!onlySelf && projectId !== null && teacherId !== null && (
        <div className="card bg-base-100 shadow p-4">
          <TeacherAvailabilityPanel projectId={projectId} teacherId={teacherId} />
        </div>
      )}
    </section>
  );
}
