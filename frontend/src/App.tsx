import { useState, type ReactElement } from "react";
import { useQuery } from "@tanstack/react-query";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./lib/api";
import { ROLE_LABELS, homeFor, navFor } from "./lib/roles";
import { LoginPage } from "./pages/LoginPage";
import { PasswordDialog } from "./components/PasswordDialog";
import { RoomsPage } from "./pages/RoomsPage";
import { TermsPage } from "./pages/TermsPage";
import { CatalogPage } from "./pages/CatalogPage";
import { TeachersPage } from "./pages/TeachersPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ProjectPage } from "./pages/ProjectPage";
import { SetupPage } from "./pages/SetupPage";
import { ReportPage } from "./pages/ReportPage";
import { AdminUsersPage } from "./pages/AdminUsersPage";
import { OfferingsPage } from "./pages/OfferingsPage";
import { MyAvailabilityPage } from "./pages/MyAvailabilityPage";
import { SchedulePage } from "./pages/SchedulePage";

export function App() {
  const [pwOpen, setPwOpen] = useState(false);
  const me = useQuery({ queryKey: ["me"], queryFn: api.me, retry: false });

  if (me.isLoading) {
    return (
      <div className="min-h-screen grid place-items-center bg-base-200">
        <div className="flex flex-col items-center gap-3 text-base-content/70">
          <span className="loading loading-spinner loading-md text-primary" />
          <span className="text-sm">در حال بارگذاری…</span>
        </div>
      </div>
    );
  }
  if (me.isError || !me.data) {
    return <LoginPage />;
  }

  const links = navFor(me.data);
  const allowed = new Set(links.map((l) => l.to));
  const guard = (path: string, element: ReactElement) =>
    allowed.has(path) ? element : <Navigate to={homeFor(me.data)} replace />;

  return (
    <div className="min-h-screen bg-base-200">
      <header className="navbar bg-primary text-primary-content px-6 sticky top-0 z-30 shadow-md">
        <div className="flex items-center gap-2">
          <span className="grid place-items-center w-8 h-8 rounded-lg bg-primary-content/15 text-lg">📅</span>
          <div className="leading-tight">
            <div className="text-base font-bold">سامانهٔ برنامه‌ریزی ترمی</div>
            <div className="text-[11px] opacity-75">بهینه‌سازی با هدف‌های سلسله‌مراتبی</div>
          </div>
        </div>
        <nav aria-label="بخش‌های سامانه" className="workspace-nav flex gap-1">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              className={({ isActive }) =>
                `btn btn-sm ${isActive ? "btn-neutral" : "btn-ghost text-primary-content"}`
              }
            >
              {link.label}
            </NavLink>
          ))}
        </nav>
        <div className="flex-1" />
        <div className="flex items-center gap-2 ms-3">
          <span className="text-sm opacity-90">{me.data.display_name}</span>
          {ROLE_LABELS[me.data.role] && ROLE_LABELS[me.data.role] !== me.data.display_name && (
            <span className="badge badge-sm badge-outline text-primary-content border-primary-content/40">
              {ROLE_LABELS[me.data.role]}
            </span>
          )}
        </div>
        <button className="btn btn-sm btn-ghost text-primary-content" onClick={() => setPwOpen(true)}>
          تغییر رمز
        </button>
        <button
          className="btn btn-sm btn-ghost text-primary-content"
          onClick={async () => {
            try {
              await api.logout();
            } finally {
              window.location.reload();
            }
          }}
        >
          خروج
        </button>
      </header>
      {me.data.must_change_password && (
        <div className="alert alert-warning rounded-none py-2 text-sm">
          <span>رمز شما هنوز کد ملی است.</span>
          <button className="btn btn-xs" onClick={() => setPwOpen(true)}>تغییر رمز</button>
        </div>
      )}
      {pwOpen && <PasswordDialog firstTime={!!me.data.must_change_password} onClose={() => setPwOpen(false)} />}
      <main className="p-6 max-w-[1500px] mx-auto">
        <Routes>
          <Route path="/" element={<Navigate to={homeFor(me.data)} replace />} />
          <Route path="/rooms" element={guard("/rooms", <RoomsPage />)} />
          <Route path="/terms" element={guard("/terms", <TermsPage />)} />
          <Route path="/teachers" element={guard("/teachers", <TeachersPage />)} />
          <Route path="/catalog" element={guard("/catalog", <CatalogPage />)} />
          <Route path="/projects" element={guard("/projects", <ProjectsPage />)} />
          <Route path="/projects/:projectId" element={guard("/projects", <ProjectPage />)} />
          <Route path="/projects/:projectId/setup" element={guard("/projects", <SetupPage />)} />
          <Route path="/projects/:projectId/runs/:runId" element={guard("/projects", <ReportPage />)} />
          <Route path="/offerings" element={guard("/offerings", <OfferingsPage />)} />
          <Route path="/availability" element={guard("/availability", <MyAvailabilityPage />)} />
          <Route path="/schedule" element={guard("/schedule", <SchedulePage />)} />
          <Route path="/admin/users" element={guard("/admin/users", <AdminUsersPage />)} />
          <Route path="*" element={<Navigate to={homeFor(me.data)} replace />} />
        </Routes>
      </main>
    </div>
  );
}