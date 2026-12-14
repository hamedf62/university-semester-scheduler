import { useQuery } from "@tanstack/react-query";
import { api, type Me } from "./api";

export const ROLE_LABELS: Record<string, string> = {
  scheduler: "مدیر سامانه",
  education_admin: "مدیر آموزش",
  department_head: "مدیر گروه",
  department_expert: "کارشناس گروه",
  teacher: "استاد"
};

/** نقش کاربر جاری (از کش react-query؛ در App یک‌بار گرفته شده است). */
export function useMe(): Me | undefined {
  return useQuery({ queryKey: ["me"], queryFn: api.me, retry: false }).data;
}

const DEPT = ["department_head", "department_expert"];

/** ورود اطلاعات پایه: استاد، گروه دانشجو، دروس گروه‌ها. */
export function canEditContent(me?: Me): boolean {
  return !!me && ["scheduler", ...DEPT].includes(me.role);
}

/** فقط مدیر سامانه مجاز به اجرای بهینه‌سازی و مدیریت کاربران است. */
export function canPlan(me?: Me): boolean {
  return me?.role === "scheduler";
}

/** دریافت/به‌روزرسانی اساتید و کاتالوگ از گلستان: فقط مدیر سامانه.
 *
 * تعریف ترم جدید یک عملیات سطح سامانه است؛ مدیر آموزش/گروه این دکمه را
 * نمی‌بیند و بک‌اند هم برایشان ۴۰۳ می‌دهد.
 */
export function canSyncGolestan(me?: Me): boolean {
  return me?.role === "scheduler";
}

export function isAdmin(me?: Me): boolean {
  return me?.role === "scheduler";
}

/** انتخاب دروس قابل ارائهٔ ترم. */
export function canChooseOfferings(me?: Me): boolean {
  return !!me && ["scheduler", ...DEPT].includes(me.role);
}

/** منوی هر نقش: [مسیر، عنوان]. */
export function navFor(me: Me): { to: string; label: string }[] {
  const role = me.role;
  const links: { to: string; label: string }[] = [];
  if (role === "scheduler") {
    links.push(
      { to: "/projects", label: "پروژه‌ها" },
      { to: "/terms", label: "نیمسال‌ها" },
      { to: "/catalog", label: "دروس و منابع" },
      { to: "/teachers", label: "اساتید" }
    );
  }
  if (["education_admin", "scheduler"].includes(role)) links.push({ to: "/rooms", label: "کلاس‌ها و ظرفیت" });
  if (canChooseOfferings(me)) links.push({ to: "/offerings", label: "دروس قابل ارائه" });
  if (DEPT.includes(role)) {
    links.push({ to: "/projects", label: "ترم‌ها" }, { to: "/teachers", label: "اساتید" });
  }
  if (role === "education_admin") {
    links.push({ to: "/teachers", label: "اساتید" }, { to: "/projects", label: "ترم‌ها" });
  }
  if (canEditContent(me) || me.teacher_id) {
    links.push({ to: "/availability", label: canEditContent(me) ? "برنامهٔ حضور اساتید" : "برنامهٔ حضور من" });
  }

  links.push({ to: "/schedule", label: "برنامهٔ هفتگی" });
  if (role === "scheduler") links.push({ to: "/admin/users", label: "پنل مدیریت" });
  const seen = new Set<string>();
  return links.filter((l) => (seen.has(l.to) ? false : (seen.add(l.to), true)));
}

/** مسیرهای مجاز هر نقش (برای محافظت از دسترسی مستقیم با URL). */
export function homeFor(me: Me): string {
  return navFor(me)[0]?.to ?? "/schedule";
}
