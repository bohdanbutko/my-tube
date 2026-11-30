import { act, fireEvent, screen } from "@testing-library/react";
import { Events } from "hls.js";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { fakeCatalog, fakeStreaming, feedItem } from "../../mocks/catalog";
import { server } from "../../mocks/server";

// jsdom has no media, so the player of hls.js is a stand-in that remembers what it was asked.
const hls = vi.hoisted(() => {
  const state = {
    created: 0,
    destroyed: 0,
    loaded: [] as string[],
    currentLevel: -1,
    listeners: new Map<string, () => void>(),
  };
  return state;
});
vi.mock("@/features/videos/hls", () => ({
  createHls: () => {
    hls.created += 1;
    return {
      levels: [{ height: 360 }, { height: 720 }],
      get currentLevel() {
        return hls.currentLevel;
      },
      set currentLevel(level: number) {
        hls.currentLevel = level;
      },
      loadSource: (url: string) => hls.loaded.push(url),
      attachMedia: () => {},
      startLoad: () => {},
      destroy: () => void (hls.destroyed += 1),
      on: (event: string, listener: () => void) => void hls.listeners.set(event, listener),
    };
  },
  hlsSupported: () => true,
  manifestUrl: (bucket: string, key: string) => `http://streaming.test/files/${bucket}/${key}`,
}));

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  Object.assign(hls, { created: 0, destroyed: 0, loaded: [], currentLevel: -1 });
  hls.listeners.clear();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  useSession.getState().setSignedIn("the-token");
  server.use(...fakeCatalog([feedItem(1), feedItem(2)]).handlers, ...fakeStreaming().handlers);
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

async function aFeed() {
  const { user } = renderApp("/");
  const card = (await screen.findByText("Video 1")).closest("a");
  if (!card) throw new Error("no card");
  return { user, card };
}

describe("the clip of a card in the feed", () => {
  it("plays the start of the lowest rendition, silent, when the pointer rests on the card", async () => {
    const { user, card } = await aFeed();

    await user.hover(card);
    expect(hls.created).toBe(0); // a pointer that only passes starts nothing
    await act(() => vi.advanceTimersByTimeAsync(500));

    expect(hls.loaded).toEqual(["http://streaming.test/files/processed-videos/1/hls/master.m3u8"]);
    act(() => hls.listeners.get(Events.MANIFEST_PARSED)?.());
    expect(hls.currentLevel).toBe(0); // the lowest: the clip is small and starts at once
    const clip = card.querySelector("video");
    expect(clip).toHaveProperty("muted", true);
    expect(clip).toHaveAttribute("aria-hidden", "true");
  });

  it("does nothing for a pointer that leaves before it rests, and stops when it leaves later", async () => {
    const { user, card } = await aFeed();

    await user.hover(card);
    await act(() => vi.advanceTimersByTimeAsync(200));
    await user.unhover(card);
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(hls.created).toBe(0);

    await user.hover(card);
    await act(() => vi.advanceTimersByTimeAsync(500));
    expect(card.querySelector("video")).not.toBeNull();
    await user.unhover(card);

    expect(card.querySelector("video")).toBeNull();
    expect(hls.destroyed).toBe(1);
  });

  it("is only a short clip: after 15 seconds the still comes back", async () => {
    const { user, card } = await aFeed();
    await user.hover(card);
    await act(() => vi.advanceTimersByTimeAsync(500));
    const clip = card.querySelector("video");
    if (!clip) throw new Error("no clip");

    Object.defineProperty(clip, "currentTime", { value: 15, configurable: true });
    fireEvent.timeUpdate(clip);

    expect(card.querySelector("video")).toBeNull();
    expect(hls.destroyed).toBe(1);
  });
});
