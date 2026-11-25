import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { fakeCatalog } from "../../mocks/catalog";
import { server } from "../../mocks/server";
import { fakeUploading } from "../../mocks/uploading";

// 10 bytes in parts of 4: 4 + 4 + 2
const video = () =>
  new File([new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])], "cats.mp4", {
    type: "video/mp4",
    lastModified: 0,
  });

beforeEach(() => {
  localStorage.clear();
  useSession.getState().setSignedIn("the-token");
});

async function fillIn(user: ReturnType<typeof renderApp>["user"], title = "Cats on a roof") {
  if (title) await user.type(screen.getByLabelText("Title"), title);
  await user.upload(screen.getByLabelText("Video file"), video());
}

describe("the upload page", () => {
  it("asks for a title and a file before it asks the service anything", async () => {
    let asked = 0;
    server.use(
      http.post(`${config.videoUploadingUrl}/uploads`, () => ((asked += 1), HttpResponse.json({}))),
    );
    const { user } = renderApp("/upload");

    await user.click(screen.getByRole("button", { name: "Upload" }));

    expect(await screen.findByText("Enter a title.")).toBeInTheDocument();
    expect(screen.getByText("Choose a video file.")).toBeInTheDocument();
    expect(asked).toBe(0);
  });

  it("uploads the video and says so", async () => {
    const { handlers, state } = fakeUploading({ partSize: 4 });
    server.use(...handlers);
    const { user } = renderApp("/upload");

    await fillIn(user);
    expect(screen.getByText("cats.mp4")).toBeInTheDocument(); // the chosen file is shown
    await user.click(screen.getByRole("button", { name: "Upload" }));

    expect(await screen.findByText("Your video is uploaded.")).toBeInTheDocument();
    expect(state.completed).toBe(1);
    // the video is not in the feed yet: it is made ready first, which takes a while for a long one
    expect(screen.getByText(/being processed/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to my videos" })).toHaveAttribute(
      "href",
      "/my-videos",
    );
  });

  it("shows how far the upload is while the parts go, and stops when asked", async () => {
    let release = () => {};
    const until = new Promise<void>((resolve) => (release = resolve));
    const { handlers, state, idle } = fakeUploading({ partSize: 4, hold: { numbers: [2], until } });
    server.use(...handlers);
    const { user } = renderApp("/upload");

    await fillIn(user);
    await user.click(screen.getByRole("button", { name: "Upload" }));

    const bar = await screen.findByRole("progressbar");
    await waitFor(() => expect(bar).toHaveAttribute("aria-valuenow", "60")); // 4 + 2 of 10 bytes, part 2 is held
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    release();
    await idle();

    expect(await screen.findByText(/Upload cancelled/)).toBeInTheDocument();
    expect(state.completed).toBe(0);
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("says the upload was interrupted, and goes on from where it stopped when asked to try again", async () => {
    let broken = true;
    const { handlers, state } = fakeUploading({
      partSize: 4,
      storageStatus: (number) => (broken && number === 2 ? 403 : undefined),
    });
    server.use(...handlers);
    const { user } = renderApp("/upload");
    await fillIn(user);
    await user.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByText(/The upload was interrupted/)).toBeInTheDocument();
    broken = false;
    state.puts.length = 0;

    await user.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByText("Your video is uploaded.")).toBeInTheDocument();
    expect(state.started).toBe(1);
    expect(state.puts.map((put) => put.length)).toEqual([4]); // only the part that was missing
  });

  it("shows under a field what the service refused", async () => {
    server.use(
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
    const { user } = renderApp("/upload");

    await fillIn(user);
    await user.click(screen.getByRole("button", { name: "Upload" }));

    expect(await screen.findByText("this kind of file is not accepted")).toBeInTheDocument();
    expect(screen.getByLabelText("Video file")).toHaveAccessibleDescription(
      "this kind of file is not accepted",
    );
    expect(within(document.body).queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("is offered to a signed-in user in the header of the pages", async () => {
    server.use(...fakeCatalog([]).handlers);
    renderApp("/");

    expect(await screen.findByRole("link", { name: "Upload" })).toHaveAttribute("href", "/upload");
  });
});
