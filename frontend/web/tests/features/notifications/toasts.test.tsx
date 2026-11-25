import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { fakeCatalog, fakeMyVideos, fakeStreaming, myVideo } from "../../mocks/catalog";
import { fakeNotifications, liveNotifications, readyEvent, sse } from "../../mocks/notification";
import { server } from "../../mocks/server";

describe("the notifications of the application", () => {
  it("tells the user that a video is ready, with a link to watch it", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(
      ...fakeCatalog([]).handlers,
      ...fakeNotifications(readyEvent(1, "Cats on a roof")).handlers,
    );

    renderApp("/");

    const toast = await screen.findByRole("status");
    expect(toast).toHaveTextContent('Your video "Cats on a roof" is ready');
    expect(await screen.findByRole("link", { name: "Watch" })).toHaveAttribute(
      "href",
      "/videos/0191a0de-0000-7000-8000-000000000001",
    );
  });

  it("tells the user why a video failed, with a link to my videos", async () => {
    useSession.getState().setSignedIn("the-token");
    const failure = sse(2, {
      video_id: "0191a0de-0000-7000-8000-000000000002",
      kind: "video_failed",
      title: "Cats",
      message: "The video is too long.",
    });
    server.use(...fakeCatalog([]).handlers, ...fakeNotifications(failure).handlers);

    renderApp("/");

    const toast = await screen.findByRole("status");
    expect(toast).toHaveTextContent('Your video "Cats" could not be processed');
    expect(toast).toHaveTextContent("The video is too long.");
    expect(screen.getByRole("link", { name: "See my videos" })).toHaveAttribute(
      "href",
      "/my-videos",
    );
  });

  it("can be dismissed", async () => {
    useSession.getState().setSignedIn("the-token");
    server.use(...fakeCatalog([]).handlers, ...fakeNotifications(readyEvent(1)).handlers);
    const { user } = renderApp("/");

    await user.click(await screen.findByRole("button", { name: "Dismiss" }));

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("brings the lists up to date at once: the video on my videos turns ready without waiting for the next look", async () => {
    useSession.getState().setSignedIn("the-token");
    const live = liveNotifications();
    server.use(
      ...fakeMyVideos([myVideo(1, "uploaded")], [myVideo(1, "ready")]).handlers,
      ...fakeStreaming().handlers,
      ...live.handlers,
    );
    renderApp("/my-videos");
    expect(await screen.findByText("Processing")).toBeInTheDocument();

    live.tell(readyEvent(1, "Video 1"));

    expect(await screen.findByRole("link", { name: /Video 1/ })).toBeInTheDocument();
    expect(screen.queryByText("Processing")).not.toBeInTheDocument();
  });
});
