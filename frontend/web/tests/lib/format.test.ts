import { describe, expect, it } from "vitest";

import { formatDuration } from "@/lib/format";

describe("formatDuration", () => {
  it.each([
    [0, "0:00"],
    [4, "0:04"],
    [4.4, "0:04"],
    [59.6, "1:00"],
    [725, "12:05"],
    [3723, "1:02:03"],
    [-3, "0:00"],
  ])("writes %s seconds as %s", (seconds, text) => {
    expect(formatDuration(seconds)).toBe(text);
  });
});
