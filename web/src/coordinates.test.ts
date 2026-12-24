import { describe, expect, it } from "vitest";

import { formatPoint } from "./coordinates";

describe("formatPoint", () => {
  it("writes the hemisphere instead of a sign", () => {
    expect(formatPoint(56.25, 26.57)).toBe("26.5700° N, 56.2500° E");
    expect(formatPoint(-45.1, -12.3)).toBe("12.3000° S, 45.1000° W");
  });
});
