import { describe, expect, it } from "vitest";

import type { Pass } from "./api";
import { passTime } from "./PassList";

describe("passTime", () => {
  it("shows the UTC day and times", () => {
    const pass = {
      start: "2026-12-14T06:52:04Z",
      end: "2026-12-14T06:53:30Z",
    } as Pass;
    expect(passTime(pass)).toBe("Mon 14 Dec, 06:52–06:53 UTC");
  });
});
