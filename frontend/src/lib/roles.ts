import { useQuery } from "@tanstack/react-query";
import { api, type Me } from "./api";

export const ROLE_LABELS: Record<string, string> = {
  scheduler: "مدیر برنامه‌ریزی",
  department_expert: "کارشناس گروه",
  education_admin: "مدیر آموزش",
  viewer: "بازدیدکننده"
};

/** نقش کاربر جاری (از کش react-query؛ در App یک‌بار گرفته شده است). */
export function useMe(): Me | undefined {
  return useQuery({ queryKey: ["me"], queryFn: api.me, retry: false }).data;
}

/** ورود اطلاعات پایه: استاد، گروه دانشجو، دروس گروه‌ها. */
export function canEditContent(me?: Me): boolean {
  return !!me && ["scheduler", "education_admin", "department_expert"].includes(me.role);
}

/** فقط مدیر برنامه‌ریزی مجاز به برنامه‌ریزی و اجرای حل‌کننده است. */
export function canPlan(me?: Me): boolean {
  return me?.role === "scheduler";
}