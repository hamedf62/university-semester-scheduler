import { describe, expect, it } from "vitest";
import { fromApiDate, toApiDate, toLocalIsoDate } from "./jalali";

describe("jalali helpers", () => {
  it("accepts dashed input", () => {
    expect(toApiDate(fromApiDate("1404-07-01"))).toBe("1404/07/01");
  });
  it("round-trips", () => {
    expect(toApiDate(fromApiDate("1405/01/01"))).toBe("1405/01/01");
  });
  it("emits latin digits", () => {
    const value = toApiDate(fromApiDate("1404/07/01"))!;
    expect(value).toBe("1404/07/01");
    expect(/[۰-۹]/.test(value)).toBe(false);
  });
  it("maps to gregorian without UTC drift", () => {
    expect(toLocalIsoDate(fromApiDate("1404/07/01")!)).toBe("2025-09-23");
  });
  it("handles 1405/01/01", () => {
    expect(toLocalIsoDate(fromApiDate("1405/01/01")!)).toBe("2026-03-21");
  });
  it("null maps to null", () => {
    expect(toApiDate(null)).toBeNull();
  });
});
