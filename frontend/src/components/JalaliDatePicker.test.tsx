import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { JalaliDatePicker } from "./JalaliDatePicker";

describe("JalaliDatePicker", () => {
  it("renders the Jalali value in Persian digits", () => {
    render(<JalaliDatePicker label="تاریخ شروع" value="1404/07/01" onChange={vi.fn()} />);
    expect(screen.getByDisplayValue("۱۴۰۴/۰۷/۰۱")).toBeInTheDocument();
  });
  it("shows label and required marker", () => {
    render(<JalaliDatePicker label="تاریخ پایان" value={null} onChange={vi.fn()} required />);
    expect(screen.getByText("تاریخ پایان")).toBeInTheDocument();
    expect(screen.getByText("*")).toBeInTheDocument();
  });
  it("renders empty for null", () => {
    render(<JalaliDatePicker label="تاریخ" value={null} onChange={vi.fn()} />);
    expect(screen.getByRole("textbox")).toHaveValue("");
  });
});
