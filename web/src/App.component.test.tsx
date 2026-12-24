// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// MapLibre needs WebGL, which jsdom lacks: a fake map records what the app asks of it.
const fake = vi.hoisted(() => ({
  sources: new Map<string, unknown>(),
  fitBounds: [] as unknown[],
}));

vi.mock("maplibre-gl", () => {
  class FakeMap {
    private handlers = new Map<string, (event?: unknown) => void>();
    addControl() {}
    on(event: string, handler: (event?: unknown) => void) {
      this.handlers.set(event, handler);
      if (event === "style.load") queueMicrotask(() => handler());
    }
    getSource(id: string) {
      return { setData: (data: unknown) => fake.sources.set(id, data) };
    }
    fitBounds(bounds: unknown) {
      fake.fitBounds.push(bounds);
    }
    remove() {}
  }
  class Control {}
  return { Map: FakeMap, NavigationControl: Control, ScaleControl: Control };
});

import App from "./App";

const footprint = {
  type: "Polygon",
  coordinates: [
    [
      [55, 23],
      [57, 23],
      [57, 25],
      [55, 23],
    ],
  ],
};

const PASSES = [
  {
    satellite: "SENTINEL-2B",
    norad_id: 42063,
    sensor: "s2-msi",
    start: "2026-12-14T06:52:00Z",
    end: "2026-12-14T06:53:00Z",
    max_elevation_deg: 80,
    orbit_direction: "descending",
    footprint,
    overlaps_window_edge: false,
  },
];

const TRACKS = { type: "FeatureCollection", features: [] };

const IMAGES = [
  {
    id: "S2B_MSIL2A_20261212",
    collection: "sentinel-2-l2a",
    satellite: "SENTINEL-2B",
    acquired: "2026-12-12T06:52:04Z",
    orbit_direction: "descending",
    relative_orbit: 120,
    cloud_cover: 3,
    footprint,
    url: "https://stac.test/items/S2B_MSIL2A_20261212",
  },
];

function respond(body: unknown) {
  return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  fake.sources.clear();
  fake.fitBounds.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const path = new URL(String(input)).pathname;
      if (path === "/v1/tracks") return respond(TRACKS);
      if (path === "/v1/passes") return respond(PASSES);
      if (path === "/v1/images") return respond(IMAGES);
      if (path === "/v1/acquisitions") {
        return respond([{ pass: PASSES[0], status: "image_found", image_ids: ["S2B_X"] }]);
      }
      throw new Error(`unexpected ${path}`);
    }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  // The app keeps its view in the address: start each test from a bare one.
  window.history.replaceState(null, "", "/");
});

const PASS_LIST = "Passes over the demonstration area";

describe("App", () => {
  it("loads tracks and passes, then shows the chosen pass's swath", async () => {
    render(<App />);
    const list = await screen.findByRole("list", { name: PASS_LIST });
    const button = within(list).getByRole("button", { name: /SENTINEL-2B/ });
    expect(screen.getByText(/1 passes in 3 days from/)).toBeInTheDocument();
    expect(fake.sources.get("tracks")).toEqual(TRACKS);

    await userEvent.click(button);
    await waitFor(() => expect(fake.fitBounds).toEqual([[55, 23, 57, 25]]));
    expect(fake.sources.get("selected")).toMatchObject({
      features: [{ geometry: footprint, properties: { sensor: "s2-msi" } }],
    });
    expect(button).toHaveAttribute("aria-pressed", "true");
  });

  it("switches to catalogue images and shows the chosen image's footprint", async () => {
    render(<App />);
    await screen.findByRole("list", { name: PASS_LIST });
    // Not drawn over the passes.
    expect(fake.sources.get("images")).toMatchObject({ features: [] });
    await userEvent.click(screen.getByLabelText("Catalogue images"));
    await waitFor(() =>
      expect(fake.sources.get("images")).toMatchObject({ features: [{ geometry: footprint }] }),
    );
    expect(screen.getByText(/1 images in the 7 days up to/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /SENTINEL-2B/ }));
    expect(screen.getByText("S2B_MSIL2A_20261212")).toBeInTheDocument();
    await waitFor(() => expect(fake.fitBounds).toEqual([[55, 23, 57, 25]]));
  });

  it("checks past passes against the catalogue only when asked", async () => {
    render(<App />);
    await screen.findByRole("list", { name: PASS_LIST });
    const calls = () =>
      vi.mocked(fetch).mock.calls.filter(([input]) => String(input).includes("/v1/acquisitions"));
    expect(calls()).toHaveLength(0);
    await userEvent.click(screen.getByLabelText("Last 30 days"));
    expect(await screen.findByText("1 of 1 past passes produced an image.")).toBeInTheDocument();
    expect(calls()).toHaveLength(1);
  });

  it("asks for a satellite when none is chosen", async () => {
    render(<App />);
    await screen.findByRole("list", { name: PASS_LIST });
    await userEvent.click(screen.getByLabelText(/Sentinel-1/));
    await userEvent.click(screen.getByLabelText(/Sentinel-2/));
    await userEvent.click(screen.getByLabelText(/Landsat/));
    await userEvent.click(screen.getByLabelText(/NISAR/));
    await userEvent.click(screen.getByLabelText(/VIIRS/));
    expect(screen.getByText("Choose at least one satellite.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /SENTINEL-2B/ })).not.toBeInTheDocument();
  });

  it("shows the API's error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: "the Marsad database is unreachable" }), {
          status: 503,
        }),
      ),
    );
    render(<App />);
    expect(await screen.findByText("the Marsad database is unreachable")).toBeInTheDocument();
  });

  it("opens the view a link asks for and keeps the address in step", async () => {
    window.history.replaceState(null, "", "/?day=2026-12-20&sat=sentinel-2&list=images");
    render(<App />);
    expect(screen.getByLabelText(/From/)).toHaveValue("2026-12-20");
    expect(screen.getByLabelText(/Sentinel-1/)).not.toBeChecked();
    expect(screen.getByRole("radio", { name: /Catalogue images/ })).toBeChecked();

    await userEvent.click(screen.getByRole("radio", { name: /Predicted passes/ }));
    expect(window.location.search).toBe("?day=2026-12-20&sat=sentinel-2&list=passes");

    await userEvent.click(screen.getByRole("button", { name: "Share this view" }));
    expect(screen.getByLabelText("MCP call")).toHaveTextContent('"satellites": [ "sentinel-2" ]');
  });

  it("draws only the swaths near the moment picked on the timeline", async () => {
    render(<App />);
    await screen.findByRole("list", { name: PASS_LIST });
    const timeline = screen.getByRole("region", { name: "Timeline" });
    // The map gets the swaths in an effect, which may run just after the list shows.
    await waitFor(() =>
      expect(fake.sources.get("footprints")).toMatchObject({
        features: [{ geometry: footprint }],
      }),
    );

    // 12:00 on the first day: the 06:52 pass is more than two hours away.
    fireEvent.change(within(timeline).getByRole("slider"), { target: { value: "12" } });
    await waitFor(() => expect(fake.sources.get("footprints")).toMatchObject({ features: [] }));

    await userEvent.click(within(timeline).getByRole("button", { name: /SENTINEL-2B/ }));
    await waitFor(() =>
      expect(fake.sources.get("footprints")).toMatchObject({
        features: [{ geometry: footprint }],
      }),
    );
    expect(within(timeline).getByText(/06:52 UTC: 1 pass within 2 h/)).toBeInTheDocument();
  });
});
