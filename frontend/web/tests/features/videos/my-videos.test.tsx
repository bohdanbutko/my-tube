import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useSession } from "@/features/auth/session-store";
import {
  EMPTY_LIST_POLLS,
  PROCESSING_POLL_MS,
  pollInterval,
} from "@/features/videos/use-my-videos";

import { renderApp } from "../../helpers/render";
import { fakeCatalog, fakeMyVideos, fakeStreaming, myVideo } from "../../mocks/catalog";
import { server } from "../../mocks/server";

afterEach(() => vi.useRealTimers());

describe("my videos", () => {
  it("shows each video with its status: a ready one is a link, one that is processing or failed is not", async () => {
    useSession.getState().setSignedIn("the-token");
    const catalog = fakeMyVideos([
      myVideo(3, "failed", "not_a_video"),
      myVideo(2, "uploaded"),
      myVideo(1, "ready"),
    ]);
    server.use(...catalog.handlers, ...fakeStreaming().handlers);

    renderApp("/my-videos");

    expect(await screen.findByRole("heading", { name: "My videos" })).toBeInTheDocument();
    const ready = await screen.findByRole("link", { name: /Video 1/ });
    expect(ready).toHaveAttribute("href", `/videos/${myVideo(1, "ready").video_id}`);
    expect(within(ready).getByText("Ready")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Video 2/ })).not.toBeInTheDocument();
    expect(screen.getByText("Processing")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("The file is not a video.")).toBeInTheDocument();
    expect(catalog.state.authorizations).toEqual(["Bearer the-token"]);
  });

  it("asks again while a video is processing, so it turns ready without a reload, and stops then", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    useSession.getState().setSignedIn("the-token");
    const catalog = fakeMyVideos([myVideo(1, "uploaded")], [myVideo(1, "ready")]);
    server.use(...catalog.handlers, ...fakeStreaming().handlers);
    renderApp("/my-videos");
    expect(await screen.findByText("Processing")).toBeInTheDocument();

    await vi.advanceTimersByTimeAsync(PROCESSING_POLL_MS);

    expect(await screen.findByRole("link", { name: /Video 1/ })).toBeInTheDocument();
    expect(screen.queryByText("Processing")).not.toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(PROCESSING_POLL_MS * 3);
    expect(catalog.state.authorizations).toHaveLength(2);
  });

  it("finds a video that the catalog learns of a moment after the list was first asked for", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeMyVideos([], [myVideo(1, "uploaded")]).handlers);
    renderApp("/my-videos");
    expect(await screen.findByRole("button", { name: "Upload a video" })).toBeInTheDocument();

    await vi.advanceTimersByTimeAsync(PROCESSING_POLL_MS);

    expect(await screen.findByText("Processing")).toBeInTheDocument();
  });

  it("offers the plus tile first, and only that to a user with no videos", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeMyVideos([]).handlers);

    renderApp("/my-videos");

    expect(await screen.findByRole("button", { name: "Upload a video" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });

  it("is one click away in the menu", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeCatalog([]).handlers, ...fakeMyVideos([]).handlers);
    const { user } = renderApp("/");

    await user.click(await screen.findByRole("link", { name: "My videos" }));

    expect(await screen.findByRole("heading", { name: "My videos" })).toBeInTheDocument();
  });

  it("sends a guest to the sign-in page", async () => {
    useSession.getState().setGuest();

    const { router } = renderApp("/my-videos");

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });
});

describe("when to ask again", () => {
  it.each([
    [
      "a video is processing",
      [myVideo(1, "ready"), myVideo(2, "uploaded")],
      50,
      PROCESSING_POLL_MS,
    ],
    ["every video is ready or failed", [myVideo(1, "ready"), myVideo(2, "failed")], 0, false],
    // An upload reaches the catalog by an event, a moment after the upload is done: the list may be empty at first.
    ["the list is empty and was only just asked", [], 1, PROCESSING_POLL_MS],
    ["the list stays empty for long", [], EMPTY_LIST_POLLS, false],
    [
      "an uploaded video is not in the list yet",
      [myVideo(1, "ready")],
      50,
      PROCESSING_POLL_MS,
      true,
    ],
  ])("when %s", (_name, items, asked, expected, waiting = false) => {
    expect(pollInterval(items, asked, waiting)).toBe(expected);
  });
});
