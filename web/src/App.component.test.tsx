// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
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
      if (event === "load") queueMicrotask(() => handler());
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
  return {
    default: { Map: FakeMap, NavigationControl: Control, ScaleControl: Control },
  };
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
      throw new Error(`unexpected ${path}`);
    }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("loads tracks and passes, then shows the chosen pass's swath", async () => {
    render(<App />);
    const button = await screen.findByRole("button", { name: /SENTINEL-2B/ });
    expect(screen.getByText(/1 passes in 3 days from/)).toBeInTheDocument();
    expect(fake.sources.get("tracks")).toEqual(TRACKS);

    await userEvent.click(button);
    await waitFor(() => expect(fake.fitBounds).toEqual([[55, 23, 57, 25]]));
    expect(fake.sources.get("selected")).toMatchObject({
      features: [{ geometry: footprint, properties: { sensor: "s2-msi" } }],
    });
    expect(button).toHaveAttribute("aria-pressed", "true");
  });

  it("asks for a satellite when none is chosen", async () => {
    render(<App />);
    await screen.findByRole("button", { name: /SENTINEL-2B/ });
    await userEvent.click(screen.getByLabelText(/Sentinel-1/));
    await userEvent.click(screen.getByLabelText(/Sentinel-2/));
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
});
