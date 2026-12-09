import { z } from "zod";

const KEY = "player-preferences";

export interface Preferences {
  volume: number;
  muted: boolean;
}

const DEFAULTS: Preferences = { volume: 1, muted: false };

const kept = z.object({
  volume: z.number().min(0).max(1).catch(DEFAULTS.volume),
  muted: z.boolean().catch(DEFAULTS.muted),
});

/** What the viewer left in the player last time. Anything that is kept but cannot be used is the default. */
export function loadPreferences(): Preferences {
  try {
    return kept.catch(DEFAULTS).parse(JSON.parse(localStorage.getItem(KEY) ?? "null"));
  } catch {
    return DEFAULTS; // not JSON, or the storage is not there
  }
}

export function forgetPreferences(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // the storage is off: there is nothing kept
  }
}

export function savePreferences(preferences: Preferences): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(preferences));
  } catch {
    // the storage is full or off: the player just forgets
  }
}
