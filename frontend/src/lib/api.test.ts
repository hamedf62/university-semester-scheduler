import { afterEach, describe, expect, it, vi } from "vitest";
import { api, setUnauthorizedHandler, type Page } from "./api";
import { fold } from "./format";

/** `listAll` باید همهٔ صفحه‌ها را پشت سر هم بخواند.
 *
 *  رگرسیون واقعی: پس از همگام‌سازی گلستان ۱٬۹۲۴ درس و ۳٬۳۵۶ استاد در
 *  سامانه بود، ولی صفحه‌ها با `size: 500` فقط صفحهٔ اول را می‌دیدند و
 *  کاربر فکر می‌کرد بقیهٔ داده‌ها گم شده‌اند.
 */
function page<T>(items: T[], total: number, pageNo: number, size: number): Page<T> {
  return { items, total, page: pageNo, size };
}

describe("api.listAll", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("به تعداد کل رکوردها صفحه می‌خواند", async () => {
    const all = Array.from({ length: 1_924 }, (_, i) => ({ id: i + 1 }));
    const calls: string[] = [];
    vi.stubGlobal("fetch", async (url: string) => {
      calls.push(url);
      const parsed = new URL(url, "http://localhost");
      const pageNo = Number(parsed.searchParams.get("page") ?? 1);
      const size = Number(parsed.searchParams.get("size") ?? 50);
      const slice = all.slice((pageNo - 1) * size, pageNo * size);
      return new Response(JSON.stringify(page(slice, all.length, pageNo, size)), {
        status: 200, headers: { "Content-Type": "application/json" }
      });
    });

    const rows = await api.listAll<{ id: number }>("courses");

    expect(rows.items).toHaveLength(1_924);
    expect(rows.total).toBe(1_924);
    expect(calls).toHaveLength(2);
    expect(calls[0]).toContain("page=1");
    expect(calls[1]).toContain("page=2");
  });

  it("برای فهرست کوتاه فقط یک درخواست می‌فرستد", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", async (url: string) => {
      calls.push(url);
      return new Response(JSON.stringify(page([{ id: 1 }], 1, 1, 1000)), {
        status: 200, headers: { "Content-Type": "application/json" }
      });
    });

    const rows = await api.listAll<{ id: number }>("faculties");

    expect(rows.items).toHaveLength(1);
    expect(calls).toHaveLength(1);
  });

  it("فیلترهای ورودی را در همهٔ صفحه‌ها نگه می‌دارد", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", async (url: string) => {
      calls.push(url);
      const parsed = new URL(url, "http://localhost");
      const pageNo = Number(parsed.searchParams.get("page") ?? 1);
      const size = Number(parsed.searchParams.get("size") ?? 50);
      const total = 2_000;
      const slice = pageNo === 1 ? new Array(size).fill({ id: 1 }) : new Array(total - size).fill({ id: 2 });
      return new Response(JSON.stringify(page(slice, total, pageNo, size)), {
        status: 200, headers: { "Content-Type": "application/json" }
      });
    });

    const rows = await api.listAll<{ id: number }>("teachers", { q: "احمد" });

    expect(rows.items).toHaveLength(2_000);
    expect(calls.every((url) => url.includes("q="))).toBe(true);
  });
});

describe("api error handling and fold()", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setUnauthorizedHandler(null);
  });

  it("handles non-JSON proxy errors without throwing Body is unusable", async () => {
    vi.stubGlobal(
      "fetch",
      async () => new Response("<html>502 Bad Gateway</html>", { status: 502 })
    );
    await expect(api.projects()).rejects.toThrow("502 Bad Gateway");
  });

  it("triggers unauthorized handler on 401 for protected endpoints", async () => {
    const on401 = vi.fn();
    setUnauthorizedHandler(on401);
    vi.stubGlobal(
      "fetch",
      async () => new Response(JSON.stringify({ detail: "not authenticated" }), { status: 401 })
    );
    await expect(api.projects()).rejects.toThrow("not authenticated");
    expect(on401).toHaveBeenCalledTimes(1);
  });

  it("normalizes Arabic/Persian chars, ZWNJ, and digits in fold()", () => {
    expect(fold("مي‌خواهم ۱۲۳ كلاس")).toBe(fold("می خواهم 123 کلاس"));
  });
});
