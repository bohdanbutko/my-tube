import { fireEvent, screen } from "@testing-library/react";
import { Events } from "hls.js";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { fakeCatalog, fakeStreaming, feedItem } from "../../mocks/catalog";
import { server } from "../../mocks/server";

// jsdom has no media, so the player of hls.js is a stand-in that knows the levels of the video.
const hls = vi.hoisted(() => {
  const listeners = new Map<string, () => void>();
  return {
    listeners,
    levels: [{ height: 360 }, { height: 480 }, { height: 720 }, { height: 1080 }],
    currentLevel: -1,
    loadSource: () => {},
    attachMedia: () => {},
    startLoad: () => {},
    destroy: () => {},
    on: (event: string, listener: () => void) => void listeners.set(event, listener),
  };
});
vi.mock("@/features/videos/hls", () => ({
  createHls: () => hls,
  hlsSupported: () => true,
  manifestUrl: () => "http://streaming.test/files/b/k",
}));

beforeEach(() => {
  localStorage.clear();
  hls.currentLevel = -1;
  hls.listeners.clear();
  useSession.getState().setSignedIn("the-token");
  server.use(...fakeCatalog([feedItem(1)]).handlers, ...fakeStreaming().handlers);
});

async function aPlayer() {
  const { user } = renderApp(`/videos/${feedItem(1).video_id}`);
  const video = await screen.findByLabelText("Video 1");
  if (!(video instanceof HTMLVideoElement)) throw new Error("the player is not a video element");
  return { user, video };
}

describe("the controls of the player", () => {
  it("lets the viewer choose the quality, highest first, and goes back to choosing by itself", async () => {
    const { user } = await aPlayer();
    expect(screen.queryByRole("combobox", { name: "Quality" })).not.toBeInTheDocument(); // the levels are not known yet

    hls.listeners.get(Events.MANIFEST_PARSED)?.();
    const quality = await screen.findByRole("combobox", { name: "Quality" });

    expect(Array.from(quality.querySelectorAll("option"), (o) => o.textContent)).toEqual([
      "Auto",
      "1080p",
      "720p",
      "480p",
      "360p",
    ]);
    await user.selectOptions(quality, "720p");
    expect(hls.currentLevel).toBe(2); // the index of 720p among the levels of the video
    await user.selectOptions(quality, "Auto");
    expect(hls.currentLevel).toBe(-1);
  });

  it("puts back the volume the viewer left, and remembers a change", async () => {
    localStorage.setItem("player-preferences", JSON.stringify({ volume: 0.3, muted: true }));

    const { video } = await aPlayer();

    expect([video.volume, video.muted]).toEqual([0.3, true]);
    video.volume = 0.8;
    video.muted = false;
    fireEvent(video, new Event("volumechange"));
    expect(JSON.parse(localStorage.getItem("player-preferences") ?? "{}")).toEqual({
      volume: 0.8,
      muted: false,
    });
  });

  it("answers the keys, and keeps the key for the player", async () => {
    const { video } = await aPlayer();
    video.volume = 0.5;

    const taken = fireEvent.keyDown(video, { key: "ArrowUp" });

    expect(video.volume).toBeCloseTo(0.6);
    expect(taken).toBe(false); // preventDefault: the browser does not also do its own thing
    expect(fireEvent.keyDown(video, { key: "Tab" })).toBe(true);
  });
});
