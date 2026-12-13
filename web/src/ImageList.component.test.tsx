// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Image } from "./api";
import ImageList, { imageDetails } from "./ImageList";

afterEach(cleanup);

const image = (id: string, collection: string, cloud: number | null): Image => ({
  id,
  collection,
  satellite: collection.startsWith("sentinel-1") ? "SENTINEL-1C" : "SENTINEL-2B",
  acquired: "2026-12-12T06:52:04Z",
  orbit_direction: "descending",
  relative_orbit: 120,
  cloud_cover: cloud,
  footprint: null,
  url: `https://stac.test/items/${id}`,
});

describe("ImageList", () => {
  it("lists images and shows the selected one's id and catalogue link", () => {
    render(
      <ImageList
        images={[image("S1C_A", "sentinel-1-grd", null), image("S2B_B", "sentinel-2-l2a", 12.4)]}
        selected={1}
        onSelect={vi.fn()}
      />,
    );
    const buttons = screen.getAllByRole("button");
    expect(buttons[0]).toHaveTextContent("SENTINEL-1C");
    expect(buttons[0]).toHaveTextContent("Sat 12 Dec, 06:52 UTC");
    expect(buttons[1]).toHaveTextContent("12% cloud");
    expect(screen.getByText("S2B_B")).toBeInTheDocument();
    expect(screen.queryByText("S1C_A")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "catalogue item" })).toHaveAttribute(
      "href",
      "https://stac.test/items/S2B_B",
    );
  });

  it("reports the chosen image", async () => {
    const onSelect = vi.fn();
    render(
      <ImageList images={[image("S1C_A", "sentinel-1-grd", null)]} selected={null} onSelect={onSelect} />,
    );
    await userEvent.click(screen.getByRole("button"));
    expect(onSelect).toHaveBeenCalledWith(0);
  });

  it("leaves out missing metadata", () => {
    expect(imageDetails({ ...image("X", "sentinel-1-grd", null), relative_orbit: null })).toBe(
      "descending",
    );
  });
});
