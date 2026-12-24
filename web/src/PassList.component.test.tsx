// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Pass } from "./api";
import PassList from "./PassList";

afterEach(cleanup);

const pass = (n: number, sensor: string): Pass => ({
  satellite: sensor === "s1-iw" ? "SENTINEL-1C" : "SENTINEL-2B",
  norad_id: n,
  sensor,
  start: `2026-12-1${n}T06:52:00Z`,
  end: `2026-12-1${n}T06:53:00Z`,
  max_elevation_deg: 71.6,
  orbit_direction: "descending",
  footprint: null,
  overlaps_window_edge: false,
});

describe("PassList", () => {
  it("lists the passes with their satellite, time and orbit", () => {
    render(<PassList passes={[pass(4, "s1-iw"), pass(5, "s2-msi")]} selected={1} onSelect={vi.fn()} />);
    const buttons = within(screen.getByRole("list")).getAllByRole("button");
    expect(buttons).toHaveLength(2);
    expect(buttons[0]).toHaveTextContent("SENTINEL-1C");
    expect(buttons[0]).toHaveTextContent("Mon 14 Dec, 06:52–06:53 UTC");
    expect(buttons[0]).toHaveTextContent("descending, max elevation 72°");
    expect(buttons[0]).toHaveAttribute("aria-pressed", "false");
    expect(buttons[1]).toHaveAttribute("aria-pressed", "true");
  });

  it("reports the chosen pass", async () => {
    const onSelect = vi.fn();
    render(<PassList passes={[pass(4, "s1-iw"), pass(5, "s2-msi")]} selected={null} onSelect={onSelect} />);
    await userEvent.click(screen.getByRole("button", { name: /SENTINEL-2B/ }));
    expect(onSelect).toHaveBeenCalledWith(1);
  });

  it("says when there is no pass", () => {
    render(<PassList passes={[]} selected={null} onSelect={vi.fn()} />);
    expect(screen.getByText("No pass in this period.")).toBeInTheDocument();
  });
});
