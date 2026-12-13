import type { ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

export const kinds = [{ code: "normal", label: "آموزشی", is_active: true }, { code: "gym", label: "سالن ورزشی", is_active: true }, { code: "old", label: "قدیمی", is_active: false }];
export function workspace(ui: ReactElement, routes: Record<string, unknown> = {}, role = "scheduler") {
  const responses: Record<string, unknown> = { "GET /room-kinds": kinds, "GET /projects": [{id: 8, name: "بهار"}, {id: 9, name: "پاییز"}], "GET /auth/me": {role}, ...routes };
  const fetcher = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const key = `${init?.method ?? "GET"} ${String(input).split("/api")[1]}`;
    const value = responses[key];
    if (value === undefined) return Response.json({ detail: `Unexpected request: ${key}` }, {status: 404});
    if (value instanceof Response) return value.clone();
    return value === null ? new Response(null, {status:204}) : Response.json(value);
  });
  const client = new QueryClient({defaultOptions:{queries:{retry:false}, mutations:{retry:false}}});
  render(<QueryClientProvider client={client}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>);
  return {client, fetcher, responses};
}
