import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it } from "vitest";
import { App } from "./App";
import type { Me } from "./lib/api";

function openApp(role: string, path = "/", teacherId: number | null = null) {
  const client = new QueryClient({ defaultOptions: { queries: { enabled: false } } });
  client.setQueryData(["me"], {
    id: 1, username: "user", display_name: "مریم", role, faculty_id: null, teacher_id: teacherId
  } satisfies Me);
  client.setQueryData(["projects"], []);
  client.setQueryData(["terms"], []);
  client.setQueryData(["manageable-teachers"], teacherId ? [{ id: teacherId, name: "مریم", is_self: true, department: "" }] : []);
  client.setQueryData(["latestRun", 1], null);
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}>
    <App />
  </MemoryRouter></QueryClientProvider>);
}

it("opens the scheduler's project workspace with project creation available", () => {
  openApp("scheduler");
  expect(screen.getByRole("heading", { name: "پروژه‌های برنامه‌ریزی" })).toBeVisible();
  expect(screen.getByRole("button", { name: "ایجاد" })).toBeEnabled();
});

it.each(["department_expert", "education_admin"])("shows %s the project without instructions to run the optimizer", role => {
  openApp(role, "/projects/1");
  expect(screen.queryByRole("heading", { name: "اجرای بهینه‌سازی" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /پیش‌نیاز/ })).toHaveAttribute("href", "/projects/1/setup");
  expect(screen.queryByText(/شروع برنامه‌ریزی/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "برنامهٔ هفتگی" }));
  expect(screen.getByText("هنوز برنامه‌ای برای این ترم تولید نشده است.")).toBeVisible();
});

it.each(["scheduler", "education_admin"])("room workspace is available to %s", role => {
  openApp(role, "/rooms");
  expect(screen.getByRole("heading", { name: "کلاس‌ها و ظرفیت" })).toBeVisible();
  expect(screen.getByRole("link", { name: "اساتید" })).toBeVisible();
});
it.each(["teacher", "department_expert", "department_head"])("room workspace denies %s direct access", role => {
  openApp(role, "/rooms");
  expect(screen.queryByRole("heading", { name: "کلاس‌ها و ظرفیت" })).toBeNull();
  expect(screen.queryByRole("link", { name: "کلاس‌ها و ظرفیت" })).toBeNull();
});

it("preserves the scheduler's run controls", () => {
  openApp("scheduler", "/projects/1");
  expect(screen.getByRole("button", { name: "شروع برنامه‌ریزی" })).toBeVisible();
});

it("offers a linked education admin personal availability without a staff teacher picker", () => {
  openApp("education_admin", "/", 7);
  fireEvent.click(screen.getByRole("link", { name: "برنامهٔ حضور من" }));
  expect(screen.getByRole("heading", { name: "مریم، خوش آمدید 👋" })).toBeVisible();
  expect(screen.getAllByRole("combobox")).toEqual([screen.getByRole("combobox", { name: "ترم" })]);
});

it("keeps the linked department head's scoped teacher picker with self selected", () => {
  openApp("department_head", "/availability", 7);
  expect(screen.getByRole("combobox", { name: "استاد" })).toHaveValue("7");
});

it.each(["department_head", "department_expert", "education_admin"])("lets %s browse terms without offering project creation", role => {
  openApp(role);
  fireEvent.click(screen.getByRole("link", { name: "ترم‌ها" }));
  expect(screen.queryByRole("button", { name: "ایجاد" })).not.toBeInTheDocument();
  expect(screen.queryByRole("textbox", { name: "نام پروژه" })).not.toBeInTheDocument();
  expect(screen.getByText("هنوز ترمی برای مشاهده در دسترس نیست.")).toBeVisible();
});

it.each([
  ["department_head", "دروس قابل ارائه در ترم", "/offerings"],
  ["department_expert", "دروس قابل ارائه در ترم", "/offerings"],
  ["education_admin", "کلاس‌ها و ظرفیت", "/rooms"]
])("takes %s from a forbidden admin URL to their main task", (role, heading, home) => {
  openApp(role, "/admin/users");
  expect(screen.getByRole("heading", { name: heading })).toBeVisible();
  const links = within(screen.getByRole("navigation")).getAllByRole("link");
  expect(links[0]).toHaveAttribute("href", home);
  expect(links[0]).toHaveAttribute("aria-current", "page");
  expect(links.map(link => link.getAttribute("href"))).not.toContain("/admin/users");
});

it.each([
  [null, "برنامهٔ هفتگی"], [7, "مریم، خوش آمدید 👋"]
] as const)("keeps the teacher landing and links scoped to teacher_id %s", (id, heading) => {
  openApp("teacher", "/projects/1/setup", id);
  expect(screen.getByRole("heading", { name: heading })).toBeVisible();
  expect(within(screen.getByRole("navigation")).getAllByRole("link").map(link => link.getAttribute("href")))
    .toEqual(id ? ["/availability", "/schedule"] : ["/schedule"]);
});
