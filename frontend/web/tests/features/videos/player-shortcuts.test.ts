import { describe, expect, it } from "vitest";

import { applyShortcut, type ShortcutTarget } from "@/features/videos/player-shortcuts";

function aVideo(state: Partial<ShortcutTarget> = {}) {
  const calls: string[] = [];
  const video: ShortcutTarget = {
    paused: true,
    currentTime: 30,
    duration: 100,
    volume: 0.5,
    muted: false,
    play: () => {
      calls.push("play");
      return Promise.resolve();
    },
    pause: () => calls.push("pause"),
    ...state,
  };
  return { video, calls };
}

describe("the keys of the player", () => {
  it.each([" ", "k"])("%j plays a video that is paused and pauses one that plays", (key) => {
    const paused = aVideo({ paused: true });
    const playing = aVideo({ paused: false });

    expect(applyShortcut(paused.video, key)).toBe(true);
    expect(applyShortcut(playing.video, key)).toBe(true);

    expect([paused.calls, playing.calls]).toEqual([["play"], ["pause"]]);
  });

  it.each([
    ["ArrowLeft", 25],
    ["j", 20],
    ["ArrowRight", 35],
    ["l", 40],
  ])("%s moves to %i seconds", (key, expected) => {
    const { video } = aVideo();

    applyShortcut(video, key);

    expect(video.currentTime).toBe(expected);
  });

  it("does not go before the start or past the end", () => {
    const start = aVideo({ currentTime: 2 });
    const end = aVideo({ currentTime: 98 });

    applyShortcut(start.video, "ArrowLeft");
    applyShortcut(end.video, "ArrowRight");

    expect([start.video.currentTime, end.video.currentTime]).toEqual([0, 100]);
  });

  it("changes the volume by a tenth, within 0 and 1, and unmutes when it is raised", () => {
    const quiet = aVideo({ volume: 0.05, muted: true });
    const loud = aVideo({ volume: 0.95 });

    applyShortcut(quiet.video, "ArrowDown");
    applyShortcut(loud.video, "ArrowUp");

    expect([quiet.video.volume, loud.video.volume]).toEqual([0, 1]);
    applyShortcut(quiet.video, "ArrowUp");
    expect([quiet.video.volume, quiet.video.muted]).toEqual([0.1, false]);
  });

  it("mutes and unmutes with m", () => {
    const { video } = aVideo();

    applyShortcut(video, "m");
    expect(video.muted).toBe(true);
    applyShortcut(video, "m");
    expect(video.muted).toBe(false);
  });

  it("leaves every other key alone", () => {
    const { video, calls } = aVideo();

    expect(applyShortcut(video, "Tab")).toBe(false);
    expect(applyShortcut(video, "a")).toBe(false);
    expect(calls).toEqual([]);
  });
});
