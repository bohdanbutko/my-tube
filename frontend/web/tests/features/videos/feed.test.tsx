import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { fakeCatalog, fakeStreaming, feedItem } from "../../mocks/catalog";
import { server } from "../../mocks/server";

const videos = (count: number) => Array.from({ length: count }, (_, i) => feedItem(count - i));

function signedIn() {
  useSession.getState().setSignedIn("the-token");
}

describe("the feed", () => {
  it("shows the ready videos with their titles and durations, each a link to its page", async () => {
    signedIn();
    server.use(...fakeCatalog(videos(2)).handlers, ...fakeStreaming().handlers);

    renderApp("/");

    expect(await screen.findByRole("heading", { name: "Latest videos" })).toBeInTheDocument();
    const link = await screen.findByRole("link", { name: /Video 2/ });
    expect(link).toHaveAttribute("href", `/videos/${feedItem(2).video_id}`);
    expect(within(link).getByText("2:05")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Video 1/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("loads the next page with the cursor when asked, until there is no more", async () => {
    signedIn();
    const catalog = fakeCatalog(videos(45));
    server.use(...catalog.handlers, ...fakeStreaming().handlers);
    const { user } = renderApp("/");

    expect(await screen.findByRole("link", { name: /Video 45/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Video 25\b/ })).not.toBeInTheDocument(); // the first page has 20
    await user.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("link", { name: /Video 25\b/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("link", { name: /Video 1\b/ })).toBeInTheDocument();

    expect(screen.getAllByRole("link", { name: /Video \d+/ })).toHaveLength(45);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(catalog.state.feedRequests.map((r) => r.cursor)).toEqual([null, "20", "40"]);
  });

  it("says so when there is no video yet, and where to add one", async () => {
    signedIn();
    server.use(...fakeCatalog([]).handlers);

    renderApp("/");

    expect(await screen.findByText("No videos yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload the first one" })).toHaveAttribute(
      "href",
      "/my-videos",
    );
  });

  it("says so when the catalog cannot be reached", async () => {
    signedIn();
    server.use(http.get(`${config.videoCatalogUrl}/videos`, () => HttpResponse.error()));

    renderApp("/");

    expect(await screen.findByRole("alert")).toHaveTextContent("The videos cannot be loaded now.");
  });

  it("fetches the preview of a video with the access token and shows what came", async () => {
    signedIn();
    const streaming = fakeStreaming();
    server.use(...fakeCatalog(videos(1)).handlers, ...streaming.handlers);

    renderApp("/");

    expect(await screen.findByRole("img", { name: "Preview of Video 1" })).toHaveAttribute(
      "src",
      "blob:preview",
    );
    expect(streaming.state.keys).toEqual(["/files/processed-videos/1/preview.jpg"]);
    expect(streaming.state.authorizations).toEqual(["Bearer the-token"]);
  });

  it("keeps the card when the preview cannot be had, with a place where the picture would be", async () => {
    signedIn();
    const streaming = fakeStreaming({ missing: true });
    server.use(...fakeCatalog(videos(1)).handlers, ...streaming.handlers);

    renderApp("/");

    expect(await screen.findByRole("link", { name: /Video 1/ })).toBeInTheDocument();
    await waitFor(() => expect(streaming.state.keys).toHaveLength(1));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("sends a guest to the sign-in page", async () => {
    useSession.getState().setGuest();

    const { router } = renderApp("/");

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });
});
