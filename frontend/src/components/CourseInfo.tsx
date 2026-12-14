import type { Course } from "../lib/api";
import { fa } from "../lib/format";

/** رنگ متمایز برای هر مقطع تحصیلی تا در یک نگاه قابل تشخیص باشد. */
export function degreeBadgeClass(degree?: string | null): string {
  if (!degree) return "badge-ghost";
  if (degree.includes("دکتر")) return "badge-accent badge-soft";
  if (degree.includes("تکمیلی") || degree.includes("ارشد")) return "badge-secondary badge-soft";
  if (degree.includes("کاردانی")) return "badge-warning badge-soft";
  return "badge-info badge-soft";
}

/**
 * نمایش استاندارد، درشت و مدرن اطلاعات کلیدی یک درس:
 * نام درس، شماره درس، تعداد واحد، مقطع درس و گروه آموزشی.
 */
export function CourseInfo({
  course,
  compact = false
}: {
  course: Pick<Course, "name" | "code" | "units" | "units_practical" | "degree_level" | "department">;
  compact?: boolean;
}) {
  return (
    <div className="min-w-0 space-y-2">
      <div className={`font-bold text-base-content leading-snug ${compact ? "text-sm" : "text-[15px]"}`}>
        {course.name}
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="badge badge-sm badge-outline font-semibold tabular-nums">
          شماره {fa(course.code)}
        </span>
        <span className="badge badge-sm badge-primary badge-soft font-semibold">
          {fa(course.units)} واحد
          {course.units_practical > 0 ? ` (${fa(course.units_practical)} عملی)` : ""}
        </span>
        {course.degree_level && (
          <span className={`badge badge-sm font-semibold ${degreeBadgeClass(course.degree_level)}`}>
            {course.degree_level}
          </span>
        )}
        {course.department && (
          <span className="badge badge-sm badge-ghost font-medium">
            {course.department}
          </span>
        )}
      </div>
    </div>
  );
}
