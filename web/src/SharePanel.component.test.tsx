// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import SharePanel from "./SharePanel";

const PAGE = { origin: "https://example.org", pathname: "/" };

afterEach(cleanup);

describe("SharePanel", () => {
  it("shows the link and the MCP call of the view, and copies them", async () => {
    const user = userEvent.setup();
    render(
      <SharePanel
        view={{ day: "2026-12-14", satellites: ["sentinel-1"], list: "passes" }}
        location={PAGE}
      />,
    );
    const link = "https://example.org/?day=2026-12-14&sat=sentinel-1&list=passes";
    expect(screen.getByRole("textbox", { name: "Link" })).toHaveValue(link);
    expect(screen.getByLabelText("MCP call")).toHaveTextContent('"tool": "next_passes"');

    await user.click(screen.getByRole("button", { name: "Copy link" }));
    expect(await navigator.clipboard.readText()).toBe(link);
    expect(screen.getByText("Link copied")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Copy MCP call" }));
    expect(await navigator.clipboard.readText()).toContain('"horizon_days": 3');
  });

  it("says why there is no MCP call", () => {
    render(
      <SharePanel
        view={{ day: "2026-12-14", satellites: ["sentinel-2"], list: "checks" }}
        location={PAGE}
      />,
    );
    expect(screen.queryByLabelText("MCP call")).not.toBeInTheDocument();
    expect(screen.getByText(/no MCP tool yet/)).toBeInTheDocument();
  });
});
