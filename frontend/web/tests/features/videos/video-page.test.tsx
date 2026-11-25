import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { fakeCatalog, fakeStreaming, feedItem } from "../../mocks/catalog";
import { server } from "../../mocks/server";

describe("the page of a video", () => {
  it("shows what the catalog knows of the video, and its preview", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeCatalog([feedItem(2), feedItem(1)]).handlers, ...fakeStreaming().handlers);

    renderApp(`/videos/${feedItem(2).video_id}`);

    expect(await screen.findByRole("heading", { name: "Video 2" })).toBeInTheDocument();
    expect(screen.getByText("About video 2")).toBeInTheDocument();
    expect(screen.getByText(/^2:05 · /)).toBeInTheDocument();
    expect(await screen.findByLabelText("Video 2")).toHaveAttribute("poster", "blob:preview");
    expect(screen.getByRole("link", { name: "All videos" })).toHaveAttribute("href", "/");
  });

  it("has a player for the video, and says so when the browser cannot play it", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeCatalog([feedItem(1)]).handlers, ...fakeStreaming().handlers);

    renderApp(`/videos/${feedItem(1).video_id}`);

    expect(await screen.findByLabelText("Video 1")).toBeInstanceOf(HTMLVideoElement); // jsdom has no media: the unsupported branch
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This browser cannot play the video.",
    );
  });

  it("says that a video that is not there, or not ready, is not available", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeCatalog([feedItem(1)]).handlers);

    renderApp("/videos/0191a0de-0000-7000-8000-000000000999");

    expect(await screen.findByText("This video is not available.")).toBeInTheDocument();
  });

  it("sends a guest to the sign-in page", async () => {
    useSession.getState().setGuest();

    const { router } = renderApp(`/videos/${feedItem(1).video_id}`);

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });
});
