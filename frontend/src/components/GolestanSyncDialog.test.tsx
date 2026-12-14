import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { GolestanSyncDialog } from "./GolestanSyncDialog";

/** رندر با همان providers واقعی اپ؛ کش مستقل تا آزمون‌ها به هم نشت نکنند. */
function renderDialog(ui: React.ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } }
  });
  return render(
    <QueryClientProvider client={client}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>
  );
}

const status = {
  configured: true, url: "https://golestan.example/ws", sec_configured: true,
  proxy: null, teachers_in_database: 12, hint: ""
};

function job(overrides: Record<string, unknown>) {
  return {
    job_id: "j1", status: "done", started_at: "2026-12-14T10:00:00Z",
    finished_at: "2026-12-14T10:04:00Z", message: "", mode: "preview",
    catalog: true, fetched: 3, stage: "done", progress: 1,
    plan: null, result: null, accounts: null, catalog_plan: null,
    catalog_result: null, conflicts: [], skipped: [], ...overrides
  };
}

const previewJob = job({
  plan: { sources: 3, creates: 2, updates: 1, unchanged: 0, conflicts: 0, deactivations: 1 },
  catalog_plan: {
    courses_creates: 2, courses_updates: 0, courses_unchanged: 4,
    rooms_creates: 1, rooms_updates: 0, rooms_unchanged: 3, conflicts: 0
  }
});

const appliedJob = job({
  job_id: "j2",
  mode: "apply",
  plan: previewJob.plan,
  result: {
    created: 2, updated: 1, unchanged: 0, deactivated: 1, skipped: 0,
    conflicts: 0, deactivated_names: ["استاد غایب"]
  }
});

/** دو POST متوالی: اول پیش‌نمایش، دوم اعمال؛ GET هم همان وضعیت را برمی‌گرداند. */
function mockSync(preview = previewJob, applied = appliedJob) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  let posts = 0;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    calls.push({ method, url, body });
    if (url.endsWith("/auth/me")) return Response.json({ role: "scheduler", username: "s" });
    if (url.endsWith("/teachers/golestan/status")) return Response.json(status);
    if (url.endsWith("/teachers/golestan/sync") && method === "POST") {
      posts += 1;
      return Response.json(posts === 1 ? preview : applied);
    }
    if (url.endsWith(`/teachers/golestan/sync/${preview.job_id}`)) return Response.json(preview);
    if (url.endsWith(`/teachers/golestan/sync/${applied.job_id}`)) return Response.json(applied);
    return Response.json({ detail: `Unexpected ${method} ${url}` }, { status: 404 });
  });
  return calls;
}

describe("GolestanSyncDialog", () => {
  it("previews with catalog and term, then applies and lists deactivations", async () => {
    const calls = mockSync();
    const onApplied = vi.fn();
    renderDialog(
      <GolestanSyncDialog open onClose={() => {}} term="1404-1" onApplied={onApplied} />
    );
    await screen.findByText("دریافت داده از گلستان");
    // دکمه تا رسیدن وضعیت گلستان غیرفعال است.
    const preview = screen.getByRole("button", { name: /پیش.*نمایش/ });
    await waitFor(() => expect(preview).toBeEnabled());
    fireEvent.click(preview);

    // پیش‌نمایش + شمردن کاتالوگ
    expect(await screen.findByText("درس جدید")).toBeVisible();
    const first = calls.find((call) => call.method === "POST");
    expect(first?.body).toMatchObject({
      apply: false, catalog: true, term: "1404-1", background: true
    });

    const apply = screen.getByRole("button", { name: /اعمال روی پایگاه/ });
    await waitFor(() => expect(apply).toBeEnabled());
    fireEvent.click(apply);

    expect(await screen.findByText(/اعمال شد:/)).toBeVisible();
    expect(onApplied).toHaveBeenCalled();
    // فهرست غیرفعال‌شده‌ها در یک details جمع‌شده است؛ بازش می‌کنیم تا ببینیم.
    fireEvent.click(await screen.findByText(/استاد غیرفعال شد/));
    expect(await screen.findByText(/- استاد غایب/)).toBeVisible();
  });

  it("resets a preview when the filter changes", async () => {
    mockSync();
    renderDialog(<GolestanSyncDialog open onClose={() => {}} />);
    await screen.findByText("دریافت داده از گلستان");
    // دکمه تا رسیدن وضعیت گلستان غیرفعال است.
    const preview = screen.getByRole("button", { name: /پیش.*نمایش/ });
    await waitFor(() => expect(preview).toBeEnabled());
    fireEvent.click(preview);

    const apply = screen.getByRole("button", { name: /اعمال روی پایگاه/ });
    await waitFor(() => expect(apply).toBeEnabled());

    // با تغییر فیلتر، عددهای پیش‌نمایش قبلی معتبر نیستند و باید پاک شوند.
    fireEvent.change(screen.getByLabelText("دانشکده (اختیاری)"), { target: { value: "فنی" } });
    expect(screen.queryByText("درس جدید")).toBeNull();
    expect(screen.getByRole("button", { name: /اعمال روی پایگاه/ })).toBeDisabled();
  });
});

describe("canSyncGolestan", () => {
  it("is limited to the scheduler role", async () => {
    const { canSyncGolestan } = await import("../lib/roles");
    expect(canSyncGolestan({ role: "scheduler" } as never)).toBe(true);
    expect(canSyncGolestan({ role: "education_admin" } as never)).toBe(false);
    expect(canSyncGolestan({ role: "department_head" } as never)).toBe(false);
    expect(canSyncGolestan(undefined)).toBe(false);
  });
});
