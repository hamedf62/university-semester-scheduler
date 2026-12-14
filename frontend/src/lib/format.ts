/** قالب‌های مشترک نمایش: ارقام فارسی، نام روز، برچسب بازه، رنگ گروه آموزشی. */

export const DAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];
export const ORDINALS = [0, 1, 2, 3, 4, 5];

/** برچسب ساعت هر بازه؛ با ساعت شروع واقعی هم‌خوان است (۸، ۱۰، …). */
export const SLOT_LABELS = ["۸–۱۰", "۱۰–۱۲", "۱۲–۱۴", "۱۴–۱۶", "۱۶–۱۸", "۱۸–۲۰"];

const FA_DIGITS = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"];

export function fa(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return String(value).replace(/\d/g, (digit) => FA_DIGITS[Number(digit)]);
}

/** نرمال‌سازی متن فارسی/عربی و ارقام برای جستجوی یکنواخت در کل سامانه. */
export function fold(value: string | null | undefined): string {
  if (!value) return "";
  return value
    .replace(/[ي]/g, "ی")
    .replace(/[ك]/g, "ک")
    .replace(/\u200c/g, " ")
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

export function dayName(day: number): string {
  return DAYS[day] ?? `روز ${day}`;
}

export function slotLabel(ordinal: number): string {
  return SLOT_LABELS[ordinal] ?? `${8 + ordinal * 2}:۰۰`;
}

export const GOAL_LABELS: Record<string, string> = {
  unassigned: "جلسات بدون زمان",
  teacher_gap: "وقفهٔ بیکاری استاد",
  noon: "کلاس در بازهٔ ۱۲–۱۴",
  student_days: "روزهای حضور دانشجو",
  student_day_gaps: "پیاپی بودن روزهای دانشجو",
  slot_preference: "تناسب ساعت با مقطع",
  student_gap: "وقفهٔ بیکاری دانشجو",
  teacher_days: "روزهای حضور استاد"
};

export const GOAL_HINTS: Record<string, string> = {
  unassigned: "هر جلسه باید زمانی بگیرد؛ این عدد باید صفر باشد.",
  teacher_gap: "فاصلهٔ خالی میان کلاس‌های یک استاد در یک روز، به ساعت.",
  noon: "کلاس‌هایی که در بازهٔ ۱۲ تا ۱۴ برگزار می‌شوند؛ کمتر بهتر است.",
  student_days: "جمع روزهای حضوری که برای هر گروه دانشجویی لازم می‌شود.",
  student_day_gaps: "تعداد روزهای خالی میان اولین و آخرین روز حضور دانشجو در هفته، وزن‌دار بر جمعیت.",
  slot_preference: "امتیاز ناهم‌خوانی ساعت با مقطع (کارشناسی صبح‌تر).",
  student_gap: "وقفهٔ بیکاری دانشجو در روز، وزن‌دار بر جمعیت گروه.",
  teacher_days: "تعداد روزهایی که هر استاد در آن کلاس دارد."
};

export const STATUS_LABELS: Record<string, string> = {
  optimal: "بهینه",
  feasible: "شدنی (بهینه اثبات نشد)",
  timeout: "زمان تمام شد",
  skipped: "اجرا نشد"
};

const PALETTE = [
  "#3b82f6", "#8b5cf6", "#ec4899", "#f59e0b", "#10b981",
  "#06b6d4", "#ef4444", "#84cc16", "#6366f1", "#14b8a6", "#f97316"
];

/** رنگ پایدار بر پایهٔ نام؛ همان گروه آموزشی همیشه یک رنگ می‌گیرد. */
export function colorFor(name: string): string {
  let hash = 0;
  for (let index = 0; index < name.length; index += 1) {
    hash = (hash * 31 + name.charCodeAt(index)) % 100000;
  }
  return PALETTE[hash % PALETTE.length];
}

export function weekLabel(weeks: number[] | null | undefined): string {
  if (!weeks || weeks.length === 0) return "هر هفته";
  const sorted = [...weeks].sort();
  if (sorted.length === 2) return "هر هفته";
  return sorted[0] === 0 ? "هفتهٔ فرد" : "هفتهٔ زوج";
}