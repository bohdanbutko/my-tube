import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";
import {
  KEEP_FOR_MS,
  loadPending,
  usePending,
  type Pending,
} from "@/features/upload/pending-uploads";
import { CATALOG_POLL_MS } from "@/features/videos/use-my-videos";

import { renderApp } from "../../helpers/render";
import { fakeMyVideos, fakeStreaming, myVideo, tokenOf } from "../../mocks/catalog";
import { server } from "../../mocks/server";
import { fakeCancelUpload, fakeUploading } from "../../mocks/uploading";

// 10 bytes in parts of 4: 4 + 4 + 2
const video = () =>
  new File([new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])], "cats.mp4", {
    type: "video/mp4",
    lastModified: 0,
  });

// What the fake service names the video it accepts.
const UPLOADED = { ...myVideo(1, "uploaded"), video_id: "video-1", title: "Cats on a roof" };

beforeEach(() => {
  localStorage.clear();
  usePending.setState({ items: [] });
  useSession.getState().setSignedIn(tokenOf("ada"));
  server.use(...fakeStreaming().handlers);
});
afterEach(() => vi.useRealTimers());

type User = ReturnType<typeof renderApp>["user"];

async function upload(user: User, title = "Cats on a roof") {
  await user.click(await screen.findByRole("button", { name: "Upload a video" }));
  const dialog = screen.getByRole("dialog");
  if (title) await user.type(within(dialog).getByLabelText("Title"), title);
  await user.upload(within(dialog).getByLabelText("Video file"), video());
  await user.click(within(dialog).getByRole("button", { name: "Upload" }));
}

describe("the plus tile of my videos", () => {
  it("asks for a title and a file before it asks the service anything", async () => {
    let asked = 0;
    server.use(
      ...fakeMyVideos([]).handlers,
      http.post(`${config.videoUploadingUrl}/uploads`, () => ((asked += 1), HttpResponse.json({}))),
    );
    const { user } = renderApp("/my-videos");

    await user.click(await screen.findByRole("button", { name: "Upload a video" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Upload" }));

    expect(await screen.findByText("Enter a title.")).toBeInTheDocument();
    expect(screen.getByText("Choose a video file.")).toBeInTheDocument();
    expect(asked).toBe(0);
  });

  it("closes the window at once, shows the tile with its progress, and stops it when asked", async () => {
    let release = () => {};
    const until = new Promise<void>((resolve) => (release = resolve));
    const { handlers, state, idle } = fakeUploading({ partSize: 4, hold: { numbers: [2], until } });
    const cancel = fakeCancelUpload();
    server.use(...handlers, ...cancel.handlers, ...fakeMyVideos([]).handlers);
    const { user } = renderApp("/my-videos");

    await upload(user);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const bar = await screen.findByRole("progressbar");
    await waitFor(() => expect(bar).toHaveAttribute("aria-valuenow", "60")); // 4 + 2 of 10 bytes, part 2 is held
    expect(screen.getByText("Cats on a roof")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    release();
    await idle();

    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
    expect(state.completed).toBe(0);
    expect(screen.queryByText("Cats on a roof")).not.toBeInTheDocument();
    await expect.poll(() => cancel.state.cancelled).toEqual(["video-1"]); // it no longer counts against the quota
  });

  it("keeps the tile as processing until the service lists the video, then shows the video instead", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { handlers, state } = fakeUploading({ partSize: 4 });
    server.use(...handlers, ...fakeMyVideos([], [], [UPLOADED]).handlers);
    const { user } = renderApp("/my-videos");

    await upload(user);

    expect(await screen.findByText("Processing")).toBeInTheDocument();
    expect(state.completed).toBe(1);
    await vi.advanceTimersByTimeAsync(CATALOG_POLL_MS * 3);
    await waitFor(() => expect(usePending.getState().items).toEqual([]));
    expect(screen.getAllByText("Cats on a roof")).toHaveLength(1); // the video of the service, not the tile too
  });

  it("says the upload was interrupted and goes on from where it stopped when asked to try again", async () => {
    let broken = true;
    const { handlers, state } = fakeUploading({
      partSize: 4,
      storageStatus: (number) => (broken && number === 2 ? 403 : undefined),
    });
    server.use(...handlers, ...fakeMyVideos([]).handlers);
    const { user } = renderApp("/my-videos");
    await upload(user);
    expect(await screen.findByText(/The upload was interrupted/)).toBeInTheDocument();
    broken = false;
    state.puts.length = 0;

    await user.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByText("Processing")).toBeInTheDocument();
    expect(state.started).toBe(1);
    expect(state.puts.map((put) => put.length)).toEqual([4]); // only the part that was missing
  });

  it("shows on the tile what the service refused, with a way to remove it", async () => {
    server.use(
      ...fakeMyVideos([]).handlers,
      http.post(`${config.videoUploadingUrl}/uploads`, () =>
        HttpResponse.json(
          {
            detail: [
              {
                loc: ["body", "content_type"],
                msg: "this kind of file is not accepted",
                type: "x",
              },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    const { user } = renderApp("/my-videos");

    await upload(user);

    expect(await screen.findByRole("alert")).toHaveTextContent("this kind of file is not accepted");
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("asks to choose the file again for an upload that a reload cut, and shows only the tiles of the user", async () => {
    const tile = (id: string, ownerId: string): Pending => ({
      id,
      ownerId,
      title: `Tile of ${ownerId}`,
      description: "",
      fileName: "cats.mp4",
      status: "interrupted",
      uploaded: 4,
      total: 10,
      startedAt: Date.now(),
    });
    const me = JSON.parse(atob(tokenOf("ada").split(".")[1] ?? "")).sub as string; // oxlint-disable-line typescript/no-unsafe-type-assertion
    usePending.setState({ items: [tile("a", me), tile("b", "somebody-else")] });
    server.use(...fakeMyVideos([]).handlers);

    renderApp("/my-videos");

    expect(await screen.findByText(`Tile of ${me}`)).toBeInTheDocument();
    expect(screen.queryByText("Tile of somebody-else")).not.toBeInTheDocument();
    expect(screen.getByText(/Choose the same file again/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("offers to upload a failed video again, with its title in the window", async () => {
    server.use(...fakeMyVideos([myVideo(1, "failed", "not_a_video")]).handlers);
    const { user } = renderApp("/my-videos");

    await user.click(await screen.findByRole("button", { name: "Upload again" }));

    expect(within(screen.getByRole("dialog")).getByLabelText("Title")).toHaveValue("Video 1");
  });
});

describe("leaving the page", () => {
  const leave = () => {
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    return event.defaultPrevented;
  };

  it("is confirmed by the browser while a file is on its way, and not otherwise", async () => {
    let release = () => {};
    const until = new Promise<void>((resolve) => (release = resolve));
    const { handlers, idle } = fakeUploading({ partSize: 4, hold: { numbers: [2], until } });
    server.use(...handlers, ...fakeMyVideos([]).handlers);
    const { user } = renderApp("/my-videos");
    await screen.findByRole("button", { name: "Upload a video" });
    expect(leave()).toBe(false);

    await upload(user);
    await screen.findByRole("progressbar");
    expect(leave()).toBe(true);

    release();
    await idle();
    await screen.findByText("Processing");
    expect(leave()).toBe(false);
  });
});

describe("the tiles that wait for the service", () => {
  it("are dropped when the service lists the video and when a day has passed", () => {
    const tile = (id: string, videoId: string | undefined, startedAt: number): Pending => ({
      id,
      ownerId: "ada",
      title: id,
      description: "",
      fileName: "cats.mp4",
      status: "sent",
      uploaded: 10,
      total: 10,
      startedAt,
      videoId,
    });
    const now = 10 * KEEP_FOR_MS;
    usePending.setState({
      items: [
        tile("listed", "v1", now),
        tile("waiting", "v2", now),
        tile("old", "v3", now - KEEP_FOR_MS),
      ],
    });

    usePending.getState().reconcile(new Set(["v1"]), now);

    expect(usePending.getState().items.map((item) => item.id)).toEqual(["waiting"]);
  });
});

describe("the tiles kept in the browser", () => {
  const tile = (extra: object = {}) => ({
    id: "p1",
    ownerId: "u1",
    title: "Cats",
    description: "",
    fileName: "cats.mp4",
    status: "interrupted",
    uploaded: 1,
    total: 10,
    startedAt: 5,
    ...extra,
  });

  it("come back as they were kept, and one that was on its way is interrupted", () => {
    localStorage.setItem(
      "pending-uploads",
      JSON.stringify([tile(), tile({ id: "p2", status: "uploading" })]),
    );

    expect(loadPending().map(({ id, status }) => [id, status])).toEqual([
      ["p1", "interrupted"],
      ["p2", "interrupted"],
    ]);
  });

  it.each([
    ["not json", "{"],
    ["not a list", '{"id": "p1"}'],
    ["a status nobody knows", JSON.stringify([tile({ status: "flying" })])],
    ["a size that is not a number", JSON.stringify([tile({ total: "big" })])],
    ["a tile without an owner", JSON.stringify([{ ...tile(), ownerId: undefined }])],
  ])("are not trusted when what is kept is %s", (_, kept) => {
    localStorage.setItem("pending-uploads", kept);

    expect(loadPending()).toEqual([]);
  });

  it("lose only the tile that is wrong, not the others", () => {
    localStorage.setItem(
      "pending-uploads",
      JSON.stringify([tile(), tile({ id: "p2", total: "big" })]),
    );

    expect(loadPending().map(({ id }) => id)).toEqual(["p1"]);
  });
});
