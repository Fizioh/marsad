// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Pass } from "./api";
import Timeline from "./Timeline";

const PASSES = [
  {
    satellite: "SENTINEL-2C",
    sensor: "s2-msi",
    start: "2026-12-14T06:52:00Z",
    end: "2026-12-14T06:54:00Z",
  },
  {
    satellite: "SENTINEL-1D",
    sensor: "s1-iw",
    start: "2026-12-14T14:31:00Z",
    end: "2026-12-14T14:33:00Z",
  },
] as Pass[];

function Harness({ onSelect = () => {} }: { onSelect?: (index: number) => void }) {
  const [time, setTime] = useState<number | null>(null);
  return (
    <Timeline
      passes={PASSES}
      day="2026-12-14"
      days={3}
      time={time}
      onTime={setTime}
      selected={null}
      onSelect={onSelect}
    />
  );
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("Timeline", () => {
  it("shows one lane per satellite and every pass at first", () => {
    render(<Harness />);
    expect(screen.getByText("All passes")).toBeInTheDocument();
    expect(screen.getByText("SENTINEL-1D")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /SENTINEL-/ })).toHaveLength(2);
  });

  it("moves the cursor to a pass when it is chosen", async () => {
    const onSelect = vi.fn();
    render(<Harness onSelect={onSelect} />);
    await userEvent.click(screen.getByRole("button", { name: /SENTINEL-1D/ }));
    expect(onSelect).toHaveBeenCalledWith(1);
    expect(screen.getByText(/Mon 14 Dec 14:31 UTC: 1 pass within 2 h/)).toBeInTheDocument();
  });

  it("scrubs to a moment and back to every pass", async () => {
    render(<Harness />);
    fireEvent.change(screen.getByRole("slider"), { target: { value: "30" } });
    expect(screen.getByText(/Tue 15 Dec 06:00 UTC: 0 passes/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show all" }));
    expect(screen.getByText("All passes")).toBeInTheDocument();
  });

  it("plays through the period", () => {
    vi.useFakeTimers();
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Play" }));
    act(() => {
      vi.advanceTimersByTime(80 * 4 * 6);
    });
    expect(screen.getByText(/Mon 14 Dec 06:00 UTC: 1 pass within 2 h/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(screen.getByRole("button", { name: "Play" })).toBeInTheDocument();
  });
});
