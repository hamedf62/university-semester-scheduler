import { useState } from "react";
import { api } from "../lib/api";

export function LoginPage() {
  const [username, setUsername] = useState("scheduler");
  const [password, setPassword] = useState("pass1234");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.login(username, password);
      window.location.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-base-200 flex items-center justify-center p-6">
      <form onSubmit={submit} className="card bg-base-100 shadow-xl w-full max-w-sm p-8 space-y-4">
        <h1 className="text-xl font-bold text-center">سامانه برنامه‌ریزی ترمی</h1>
        <label className="form-control">
          <span className="label-text mb-1">نام کاربری</span>
          <input className="input input-bordered" value={username}
                 onChange={(e) => setUsername(e.target.value)} />
        </label>
        <label className="form-control">
          <span className="label-text mb-1">رمز عبور</span>
          <input type="password" className="input input-bordered" value={password}
                 onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p className="text-error text-sm">{error}</p>}
        <button className="btn btn-primary" disabled={busy}>
          {busy ? "در حال ورود…" : "ورود"}
        </button>
        <p className="text-xs text-base-content/60 text-center">
          نمونه: scheduler / pass1234
        </p>
      </form>
    </div>
  );
}
