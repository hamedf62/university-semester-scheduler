import { useQuery } from "@tanstack/react-query";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./lib/api";
import { LoginPage } from "./pages/LoginPage";
import { TermsPage } from "./pages/TermsPage";
import { CatalogPage } from "./pages/CatalogPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ProjectPage } from "./pages/ProjectPage";
import { SetupPage } from "./pages/SetupPage";
import { ReportPage } from "./pages/ReportPage";

const links = [
  { to: "/projects", label: "پروژه‌ها" },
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
      <header className="navbar bg-primary text-primary-content px-6 sticky top-0 z-30">
        <span className="text-lg font-bold">سامانه برنامه‌ریزی ترمی دانشگاه</span>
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
        <span className="text-sm opacity-80 ml-3">{me.data.display_name}</span>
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
