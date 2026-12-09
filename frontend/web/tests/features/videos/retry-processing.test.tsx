import { act, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";
import { useRetries } from "@/features/videos/retries";
import { CATALOG_POLL_MS } from "@/features/videos/use-my-videos";

import { renderApp } from "../../helpers/render";
import { fakeMyVideos, fakeStreaming, myVideo } from "../../mocks/catalog";
import { server } from "../../mocks/server";
import { fakeRetry } from "../../mocks/uploading";

beforeEach(() => {
  useRetries.setState({ stages: {} });
  vi.useFakeTimers({ shouldAdvanceTime: true });
  useSession.getState().setSignedIn("the-token");
});
afterEach(() => vi.useRealTimers());

const NOT_HELPED = ["not_a_video", "too_long", "too_large"];

describe("a video that failed, in my videos", () => {
  it("says so too when the request does not get through at all", async () => {
    server.use(
      ...fakeMyVideos([myVideo(1, "failed", "retries_exhausted", true)])
        .handlers,
      http.post(`${config.videoUploadingUrl}/uploads/:id/retry`, () =>
        HttpResponse.error(),
      ),
      ...fakeStreaming().handlers,
    );
    const { user } = renderApp("/my-videos");

    await user.click(
      await screen.findByRole("button", { name: "Process again" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "could not be asked",
    );
    expect(screen.getByText("Processing kept failing.")).toBeInTheDocument();
  });

  it("can be processed again when that could help, and offers only a new upload when it could not", async () => {
    server.use(
      ...fakeMyVideos([
        myVideo(1, "failed", "retries_exhausted", true),
        myVideo(2, "failed", NOT_HELPED[0], false),
      ]).handlers,
      ...fakeStreaming().handlers,
    );

    renderApp("/my-videos");

    expect(
      await screen.findAllByRole("button", { name: "Upload again" }),
    ).toHaveLength(2);
    expect(
      screen.getAllByRole("button", { name: "Process again" }),
    ).toHaveLength(1);
  });

  it("asks for it, shows that it is processing at once, and goes on to show the result", async () => {
    const retry = fakeRetry();
    // the list still says failed for a moment (the catalog has not read the request), then processing, then ready
    const list = fakeMyVideos(
      [myVideo(1, "failed", "retries_exhausted", true)],
      [myVideo(1, "failed", "retries_exhausted", true)],
      [myVideo(1, "uploaded")],
      [myVideo(1, "ready")],
    );
    server.use(
      ...list.handlers,
      ...retry.handlers,
      ...fakeStreaming().handlers,
    );
    const { user } = renderApp("/my-videos");

    await user.click(
      await screen.findByRole("button", { name: "Process again" }),
    );

    expect(retry.state.asked).toEqual([myVideo(1, "failed").video_id]);
    expect(retry.state.authorizations).toEqual(["Bearer the-token"]);
    expect(await screen.findByText("Processing")).toBeInTheDocument();
    expect(
      screen.queryByText("Processing kept failing."),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Process again" }),
    ).not.toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(CATALOG_POLL_MS * 3));

    expect(
      await screen.findByRole("link", { name: /Video 1/ }),
    ).toBeInTheDocument();
  });

  it("shows the failure and the button again when the second try fails too", async () => {
    const failed = myVideo(1, "failed", "retries_exhausted", true);
    server.use(
      ...fakeMyVideos([failed], [myVideo(1, "uploaded")], [failed]).handlers,
      ...fakeRetry().handlers,
      ...fakeStreaming().handlers,
    );
    const { user } = renderApp("/my-videos");
    await user.click(
      await screen.findByRole("button", { name: "Process again" }),
    );
    expect(await screen.findByText("Processing")).toBeInTheDocument();

    await act(() => vi.advanceTimersByTimeAsync(CATALOG_POLL_MS * 3));

    expect(
      await screen.findByText("Processing kept failing."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Process again" }),
    ).toBeInTheDocument();
  });

  it("says so when the request is refused, and leaves the video as it was", async () => {
    server.use(
      ...fakeMyVideos([myVideo(1, "failed", "retries_exhausted", true)])
        .handlers,
      ...fakeRetry(404).handlers,
      ...fakeStreaming().handlers,
    );
    const { user } = renderApp("/my-videos");

    await user.click(
      await screen.findByRole("button", { name: "Process again" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "could not be asked",
    );
    expect(screen.getByText("Processing kept failing.")).toBeInTheDocument();
  });
});
