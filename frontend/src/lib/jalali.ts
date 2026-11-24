import DateObject from "react-date-object";
import persian from "react-date-object/calendars/persian";
import persian_fa from "react-date-object/locales/persian_fa";
import persian_en from "react-date-object/locales/persian_en";
import gregorian from "react-date-object/calendars/gregorian";

export const FA_LOCALE = persian_fa;
export const API_LOCALE = { ...persian_fa, digits: persian_en.digits };
export const JALALI_FORMAT = "YYYY/MM/DD";

export function toApiDate(object: DateObject | null | undefined): string | null {
  if (!object) return null;
  return new DateObject(object).convert(persian, API_LOCALE).format(JALALI_FORMAT);
}

export function fromApiDate(value: string | null | undefined): DateObject | null {
  if (!value) return null;
  return new DateObject({
    date: value.replace(/-/g, "/"),
    format: JALALI_FORMAT,
    calendar: persian,
    locale: API_LOCALE
  });
}

export function toLocalIsoDate(object: DateObject): string {
  return object.convert(gregorian).toDate().toLocaleDateString("en-CA");
}

export function todayJalali(): string {
  return new DateObject({ calendar: persian, locale: API_LOCALE }).format(JALALI_FORMAT);
}
