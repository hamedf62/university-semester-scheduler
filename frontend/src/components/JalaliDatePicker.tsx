import DatePicker from "react-multi-date-picker";
import DateObject from "react-date-object";
import persian from "react-date-object/calendars/persian";
import { FA_LOCALE, toApiDate } from "../lib/jalali";

interface Props {
  label: string;
  value: string | null;
  onChange: (value: string | null) => void;
  required?: boolean;
  error?: string;
}

/** تنها راه انتخاب تاریخ. مقدار ورودی/خروجی رشتهٔ شمسی با ارقام لاتین است
 *  (پکیج با DateObject ورودی را خالی نشان می‌دهد). */
export function JalaliDatePicker({ label, value, onChange, required, error }: Props) {
  return (
    <label className="form-control w-full">
      <span className="label-text mb-1">
        {label}
        {required && <span className="text-error"> *</span>}
      </span>
      <DatePicker
        value={value ?? ""}
        onChange={(date: DateObject | string | null) =>
          onChange(typeof date === "string" ? date || null : toApiDate(date))
        }
        calendar={persian}
        locale={FA_LOCALE}
        format="YYYY/MM/DD"
        calendarPosition="bottom-right"
        inputClass={`input input-bordered w-full ${error ? "input-error" : ""}`}
      />
      {error && <span className="text-error text-sm mt-1">{error}</span>}
    </label>
  );
}
