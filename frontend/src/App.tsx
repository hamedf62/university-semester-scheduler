import { useQuery } from "@tanstack/react-query";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./lib/api";
import { ROLE_LABELS } from "./lib/roles";
import { LoginPage } from "./pages/LoginPage";
import { TermsPage } from "./pages/TermsPage";
import { CatalogPage } from "./pages/CatalogPage";
import { TeachersPage } from "./pages/TeachersPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ProjectPage } from "./pages/ProjectPage";
import { SetupPage } from "./pages/SetupPage";
import { ReportPage } from "./pages/ReportPage";

const links = [
  { to: "/projects", label: "پروژه‌ها" },
  { to: "/teachers", label: "اساتید" },
  { to: "/terms", label: "نیمسال‌ها" },
  { to: "/catalog", label: "دروس و منابع" }
];

export function App() {
  const me = useQuery({ queryKey: ["me"], queryFn: api.me, retry: false });

  if (me.isLoading) {
    return <div className="p-10 text-center">در حال بارگذاری…</div>;
  }
  if (me.isError || !me.data) {
    return <LoginPage />;
  }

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
        <nav className="flex gap-1 mr-8">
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
        <div className="flex items-center gap-2 ml-3">
          <span className="text-sm opacity-90">{me.data.display_name}</span>
          {ROLE_LABELS[me.data.role] && ROLE_LABELS[me.data.role] !== me.data.display_name && (
            <span className="badge badge-sm badge-outline text-primary-content border-primary-content/40">
              {ROLE_LABELS[me.data.role]}
            </span>
          )}
        </div>
        <button
          className="btn btn-sm btn-ghost text-primary-content"
          onClick={async () => {
            await api.logout();
            window.location.reload();
          }}
        >
          خروج
        </button>
      </header>
      <main className="p-6 max-w-[1500px] mx-auto">
        <Routes>
          <Route path="/" element={<Navigate to="/projects" replace />} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="/teachers" element={<TeachersPage />} />
          <Route path="/catalog" element={<CatalogPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/:projectId" element={<ProjectPage />} />
          <Route path="/projects/:projectId/setup" element={<SetupPage />} />
          <Route path="/projects/:projectId/runs/:runId" element={<ReportPage />} />
        </Routes>
      </main>
    </div>
  );
}