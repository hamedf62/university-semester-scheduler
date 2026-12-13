import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";

/** تغییر رمز عبور؛ استاد پس از اولین ورود (رمز پیش‌فرض = کد ملی) به آن پیشنهاد می‌شود. */
export function PasswordDialog({ onClose, firstTime }: { onClose: () => void; firstTime: boolean }) {
  const qc = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (next.length < 6) return setError("رمز جدید باید دست‌کم ۶ نویسه باشد.");
    if (next !== again) return setError("تکرار رمز با رمز جدید یکسان نیست.");
    setBusy(true);
    setError(null);
    try {
      await api.changePassword(current, next);
      await qc.invalidateQueries({ queryKey: ["me"] });
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const field = (label: string, value: string, set: (v: string) => void, auto: string) => (
    <label className="form-control">
      <span className="label-text mb-1">{label}</span>
      <input type="password" dir="ltr" className="input input-bordered" value={value}
        autoComplete={auto} onChange={(e) => set(e.target.value)} />
    </label>
  );

  return (
    <dialog className="modal modal-open">
      <form onSubmit={submit} className="modal-box space-y-3">
        <h3 className="text-lg font-bold">تغییر رمز عبور</h3>
        {firstTime && (
          <p className="text-sm text-base-content/70">
            رمز فعلی شما همان کد ملی است. برای امنیت بیشتر رمز تازه‌ای بگذارید.
          </p>
        )}
        {field("رمز فعلی", current, setCurrent, "current-password")}
        {field("رمز جدید", next, setNext, "new-password")}
        {field("تکرار رمز جدید", again, setAgain, "new-password")}
        {error && <p className="text-sm text-error">{error}</p>}
        <div className="modal-action">
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            {firstTime ? "بعداً" : "انصراف"}
          </button>
          <button className="btn btn-primary" disabled={busy || !current || !next}>ذخیره</button>
        </div>
      </form>
    </dialog>
  );
}
