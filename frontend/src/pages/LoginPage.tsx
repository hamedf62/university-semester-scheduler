import { useState } from "react";
import { api } from "../lib/api";

export function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [visible, setVisible] = useState(false);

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
    <main className="login-shell">
      <div className="login-layout">
      <section className="login-intro" aria-label="معرفی سامانه">
        <p className="login-kicker">دفتر برنامه‌ریزی دانشگاه</p>
        <h1>برنامهٔ نیمسال</h1>
        <p>ساعت حضور، ارائهٔ درس و ظرفیت کلاس‌ها را در یک برنامهٔ هفتگی هماهنگ کنید.</p>
        <dl className="login-steps">
          <div><dt>۰۱ · استاد</dt><dd>اعلام زمان‌های آزاد</dd></div>
          <div><dt>۰۲ · گروه آموزشی</dt><dd>انتخاب درس‌های ترم</dd></div>
          <div><dt>۰۳ · مدیریت آموزش</dt><dd>تخصیص فضا و بررسی برنامه</dd></div>
        </dl>
      </section>
      <form onSubmit={submit} className="login-form" aria-labelledby="sign-in-title">
        <h2 id="sign-in-title">ورود به سامانه</h2>
        <p>با حساب دانشگاهی خود وارد شوید.</p>
        <label htmlFor="username">نام کاربری</label>
        <input id="username" className="input input-bordered" autoComplete="username" autoCapitalize="none" spellCheck={false} dir="auto" required value={username} onChange={e=>setUsername(e.target.value)}/>
        <div className="password-caption"><label htmlFor="password">رمز عبور</label><button type="button" aria-controls="password" aria-pressed={visible} onClick={()=>setVisible(!visible)}>{visible?'پنهان کردن رمز':'نمایش رمز'}</button></div>
        <input id="password" type={visible?'text':'password'} className="input input-bordered" autoComplete="current-password" dir="ltr" required value={password} onChange={e=>setPassword(e.target.value)}/>
        {error && <p role="alert" className="text-error">{error}</p>}
        <button className="login-submit" disabled={busy}>{busy?'در حال ورود…':'ورود'}</button>
        <p className="login-help">حساب ندارید یا رمز را فراموش کرده‌اید؟ با مدیر سامانهٔ دانشگاه تماس بگیرید.</p>
      </form></div>
    </main>
  );
}