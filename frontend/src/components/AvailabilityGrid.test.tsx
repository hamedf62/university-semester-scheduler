import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AvailabilityGrid } from "./AvailabilityGrid";
import type { TimeSlot } from "../lib/api";

const slots: TimeSlot[] = [0, 1, 2, 3, 4, 5].flatMap((day) =>
  [0, 1, 2, 3, 4, 5].map((ordinal) => ({
    id: day * 10 + ordinal + 1,
    day_of_week: day,
    ordinal,
    start_time: `${8 + ordinal * 2}:00`,
    end_time: `${10 + ordinal * 2}:00`,
    weight: 4
  }))
);

describe("AvailabilityGrid", () => {
  it("renders one cell per day per slot", () => {
    render(<AvailabilityGrid slots={slots} windows={[]} onChange={vi.fn()} />);
    // «شنبه» در «یکشنبه» و «سه‌شنبه» هم هست؛ پس لنگر ابتدای رشته لازم است
    expect(screen.getAllByRole("button", { name: /^شنبه / }).length).toBe(6);
    expect(screen.getAllByRole("button", { name: /^چهارشنبه / }).length).toBe(6);
  });

  it("emits a single-slot window on click", () => {
    const onChange = vi.fn();
    render(<AvailabilityGrid slots={slots} windows={[]} onChange={onChange} />);
    fireEvent.mouseDown(screen.getByLabelText("شنبه 8:00–10:00"));
    expect(onChange.mock.calls.at(-1)![0]).toEqual([
      { day_of_week: 0, start_ordinal: 0, end_ordinal: 0 }
    ]);
  });

  it("syncs when the parent loads saved windows", () => {
    // رگرسیون: شبکه فقط یک‌بار از props مقدار می‌گرفت و پنجره‌های
    // ذخیره‌شدهٔ استاد هرگز نمایش داده نمی‌شدند.
    const { rerender } = render(
      <AvailabilityGrid slots={slots} windows={[]} onChange={vi.fn()} />
    );
    expect(
      screen.getByLabelText("یکشنبه 12:00–14:00").getAttribute("aria-pressed")
    ).toBe("false");

    rerender(
      <AvailabilityGrid
        slots={slots}
        windows={[{ day_of_week: 1, start_ordinal: 2, end_ordinal: 2 }]}
        onChange={vi.fn()}
      />
    );
    expect(
      screen.getByLabelText("یکشنبه 12:00–14:00").getAttribute("aria-pressed")
    ).toBe("true");
  });

  it("clears everything", () => {
    const onChange = vi.fn();
    render(
      <AvailabilityGrid
        slots={slots}
        windows={[{ day_of_week: 0, start_ordinal: 0, end_ordinal: 5 }]}
        onChange={onChange}
      />
    );
    fireEvent.click(screen.getByText("پاک کردن"));
    expect(onChange).toHaveBeenCalledWith([]);
  });
});
