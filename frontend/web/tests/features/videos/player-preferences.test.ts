import { beforeEach, describe, expect, it } from "vitest";

import { loadPreferences, savePreferences } from "@/features/videos/player-preferences";

beforeEach(() => localStorage.clear());

describe("what the player remembers", () => {
  it("is full volume and not muted until the user changes it", () => {
    expect(loadPreferences()).toEqual({ volume: 1, muted: false });
  });

  it("gives back what was saved", () => {
    savePreferences({ volume: 0.4, muted: true });

    expect(loadPreferences()).toEqual({ volume: 0.4, muted: true });
  });

  it.each(["not json", '{"volume": "loud"}', '{"volume": 7, "muted": 1}', "null"])(
    "does not trust what is kept (%s)",
    (kept) => {
      localStorage.setItem("player-preferences", kept);

      const { volume, muted } = loadPreferences();

      expect(volume).toBeGreaterThanOrEqual(0);
      expect(volume).toBeLessThanOrEqual(1);
      expect(typeof muted).toBe("boolean");
    },
  );
});
