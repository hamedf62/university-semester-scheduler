import { useState } from "react";
import { api } from "../lib/api";

export function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!username.trim() || !password) return;
    setBusy(true);
    setError(null);
    try {
      await api.login(username.trim(), password);
      window.location.reload();
    } catch (err) {
      setError((err as Error).message || "ورود ناموفق بود.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-base-200 flex items-center justify-center p-6">
      <form onSubmit={submit} className="card bg-base-100 shadow-xl w-full max-w-sm p-8 space-y-4">
        <div className="text-center space-y-2">
          <div className="mx-auto w-12 h-12 rounded-2xl bg-primary/10 text-primary grid place-items-center text-2xl">
            🗓
          </div>
          <h1 className="text-xl font-bold">سامانه برنامه‌ریزی ترمی</h1>
          <p className="text-xs text-base-content/60">دانشکده علوم انسانی — دانشگاه یزد</p>
        </div>

        <label className="form-control">
          <span className="label-text mb-1">نام کاربری</span>
          <input
            className="input input-bordered"
            value={username}
            autoComplete="username"
            autoFocus
            dir="ltr"
            onChange={(e) => setUsername(e.target.value)}
          />
        </label>
        <label className="form-control">
          <span className="label-text mb-1">رمز عبور</span>
          <input
            type="password"
            className="input input-bordered"
            value={password}
            autoComplete="current-password"
            dir="ltr"
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && <p className="text-error text-sm">{error}</p>}
        <button className="btn btn-primary" disabled={busy || !username.trim() || !password}>
          {busy ? "در حال ورود…" : "ورود"}
        </button>
        <p className="text-xs text-base-content/60 text-center">
          حساب کاربری را مدیر سامانه تعریف می‌کند.
        </p>
      </form>
    </div>
  );
}