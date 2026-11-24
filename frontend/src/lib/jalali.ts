/** تبدیل و قالب‌بندی تاریخ شمسی، بدون هیچ وابستگی بیرونی.
 *  الگوریتم تبدیل همان الگوریتم شناخته‌شدهٔ jalaali-js است که
 *  با تقویم رسمی ایران تا سال ۱۱۷۸ شمسی مطابقت دارد. */

const BREAKS = [
  -61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097, 2192, 2262, 2324,
  2394, 2456, 3178
];

const div = (a: number, b: number) => ~~(a / b);
const mod = (a: number, b: number) => a - ~~(a / b) * b;

function jalCal(jy: number): { leap: number; gy: number; march: number } {
  const bl = BREAKS.length;
  const gy = jy + 621;
  let leapJ = -14;
  let jp = BREAKS[0];
  let jump = 0;
  if (jy < jp || jy >= BREAKS[bl - 1]) throw new Error("سال شمسی خارج از محدوده است");

  for (let i = 1; i < bl; i += 1) {
    const jm = BREAKS[i];
    jump = jm - jp;
    if (jy < jm) break;
    leapJ += div(jump, 33) * 8 + div(mod(jump, 33), 4);
    jp = jm;
  }
  let n = jy - jp;
  leapJ += div(n, 33) * 8 + div(mod(n, 33) + 3, 4);
  if (mod(jump, 33) === 4 && jump - n === 4) leapJ += 1;

  const leapG = div(gy, 4) - div((div(gy, 100) + 1) * 3, 4) - 150;
  const march = 20 + leapJ - leapG;

  if (jump - n < 6) n = n - jump + div(jump + 4, 33) * 33;
  let leap = mod(mod(n + 1, 33) - 1, 4);
  if (leap === -1) leap = 4;
  return { leap, gy, march };
}

/** شمارهٔ روز جولیَن از تاریخ میلادی */
function g2d(gy: number, gm: number, gd: number): number {
  let d = div((gy + div(gm - 8, 6) + 100100) * 1461, 4);
  d += div(153 * mod(gm + 9, 12) + 2, 5) + gd - 34840408;
  d -= div(div(gy + 100100 + div(gm - 8, 6), 100) * 3, 4) - 752;
  return d;
}

/** تاریخ میلادی از شمارهٔ روز جولیَن */
function d2g(jdn: number): { gy: number; gm: number; gd: number } {
  let j = 4 * jdn + 139361631;
  j += div(div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908;
  const i = div(mod(j, 1461), 4) * 5 + 308;
  const gd = div(mod(i, 153), 5) + 1;
  const gm = mod(div(i, 153), 12) + 1;
  const gy = div(j, 1461) - 100100 + div(8 - gm, 6);
  return { gy, gm, gd };
}

function j2d(jy: number, jm: number, jd: number): number {
  const { gy, march } = jalCal(jy);
  return g2d(gy, 3, march) + (jm - 1) * 31 - div(jm, 7) * (jm - 7) + jd - 1;
}

function d2j(jdn: number): { jy: number; jm: number; jd: number } {
  const g = d2g(jdn);
  const gy = g.gy;
  let jy = gy - 621;
  const r = jalCal(jy);
  const gdn = g2d(gy, 3, r.march);
  let jd: number;
  let jm: number;
  let k = jdn - gdn;
  if (k >= 0) {
    if (k <= 185) {
      jm = 1 + div(k, 31);
      jd = mod(k, 31) + 1;
      return { jy, jm, jd };
    }
    k -= 186;
  } else {
    jy -= 1;
    k += 179;
    if (r.leap === 1) k += 1;
  }
  jm = 7 + div(k, 30);
  jd = mod(k, 30) + 1;
  return { jy, jm, jd };
}

export const FA_DIGITS = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"];
export const JALALI_FORMAT = "YYYY/MM/DD";
export const MONTH_NAMES = [
  "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
  "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
];
export const WEEK_DAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"];

/** ارقام لاتین → فارسی */
export function toFaDigits(text: string | number): string {
  return String(text).replace(/\d/g, (d) => FA_DIGITS[Number(d)]);
}

/** ارقام فارسی/عربی → لاتین (برای ورودی کاربر) */
export function toLatinDigits(text: string): string {
  return text
    .replace(/[۰-۹]/g, (d) => String(FA_DIGITS.indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)));
}

export function daysInMonth(jy: number, jm: number): number {
  if (jm <= 6) return 31;
  if (jm <= 11) return 30;
  return jalCal(jy).leap === 1 ? 30 : 29;
}

/** ۰ = شنبه … ۶ = جمعه */
export function weekdayOf(jy: number, jm: number, jd: number): number {
  const { gy, gm, gd } = d2g(j2d(jy, jm, jd));
  return (new Date(Date.UTC(gy, gm - 1, gd)).getUTCDay() + 1) % 7;
}

/** «1404-07-01» یا «۱۴۰۴/۷/۱» → «1404/07/01» */
export function normalizeJalali(value: string | null | undefined): string | null {
  if (!value) return null;
  const parts = toLatinDigits(value).replace(/-/g, "/").split("/");
  if (parts.length !== 3) return null;
  const [y, m, d] = parts.map((part) => Number(part.trim()));
  if (!y || !m || !d) return null;
  if (m < 1 || m > 12 || d < 1 || d > daysInMonth(y, m)) return null;
  return `${y}/${String(m).padStart(2, "0")}/${String(d).padStart(2, "0")}`;
}

export function todayJalali(): string {
  const now = new Date();
  const { jy, jm, jd } = d2j(g2d(now.getFullYear(), now.getMonth() + 1, now.getDate()));
  return `${jy}/${String(jm).padStart(2, "0")}/${String(jd).padStart(2, "0")}`;
}

/** تاریخ شمسی → ISO میلادی (en-CA) */
export function toLocalIsoDate(value: string): string | null {
  const normalized = normalizeJalali(value);
  if (!normalized) return null;
  const [jy, jm, jd] = normalized.split("/").map(Number);
  const { gy, gm, gd } = d2g(j2d(jy, jm, jd));
  return `${gy}-${String(gm).padStart(2, "0")}-${String(gd).padStart(2, "0")}`;
}

/** برای سازگاری با کدهای قبلی */
export const toApiDate = (value: string | null | undefined): string | null => normalizeJalali(value);
export const fromApiDate = (value: string | null | undefined): string | null => normalizeJalali(value);

export function addMonths(jy: number, jm: number, delta: number): { jy: number; jm: number } {
  const total = jy * 12 + (jm - 1) + delta;
  return { jy: Math.floor(total / 12), jm: (total % 12) + 1 };
}