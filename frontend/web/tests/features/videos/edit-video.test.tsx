import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { AUTHOR, fakeCatalog, fakeStreaming, feedItem, tokenOf } from "../../mocks/catalog";
import { server } from "../../mocks/server";

const page = `/videos/${feedItem(2).video_id}`;
const SOMEBODY = "0191a0de-0000-7000-8000-0000000000bb";

function open(account: string, editing: { status?: number } = {}) {
  useSession.getState().setSignedIn(tokenOf(account));
  const catalog = fakeCatalog([feedItem(2)], editing);
  server.use(...catalog.handlers, ...fakeStreaming().handlers);
  return { catalog, ...renderApp(page) };
}

beforeEach(() => useSession.getState().setGuest());

describe("editing the title and the description of a video", () => {
  it("is offered to the author and to nobody else", async () => {
    open(SOMEBODY);
    expect(await screen.findByRole("heading", { name: "Video 2" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("sends the new text with the token, and the page shows it", async () => {
    const { catalog, user } = open(AUTHOR);

    await user.click(await screen.findByRole("button", { name: "Edit" }));
    expect(screen.getByLabelText("Title")).toHaveValue("Video 2");
    expect(screen.getByLabelText("Description")).toHaveValue("About video 2");
    await user.clear(screen.getByLabelText("Title"));
    await user.type(screen.getByLabelText("Title"), "A better title");
    await user.clear(screen.getByLabelText("Description"));
    await user.type(screen.getByLabelText("Description"), "A better text");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("heading", { name: "A better title" })).toBeInTheDocument();
    expect(screen.getByText("A better text")).toBeInTheDocument();
    expect(screen.queryByLabelText("Title")).not.toBeInTheDocument(); // the form is closed
    expect(catalog.state.edits).toEqual([
      {
        videoId: feedItem(2).video_id,
        authorization: `Bearer ${tokenOf(AUTHOR)}`,
        body: { title: "A better title", description: "A better text" },
      },
    ]);
  });

  it("does not ask the catalog about a blank title", async () => {
    const { catalog, user } = open(AUTHOR);

    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await user.clear(screen.getByLabelText("Title"));
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("A title has 1 to 100 characters.")).toBeInTheDocument();
    expect(catalog.state.edits).toEqual([]);
  });

  it("can be given up: nothing is sent and the text stays", async () => {
    const { catalog, user } = open(AUTHOR);

    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await user.type(screen.getByLabelText("Title"), " and more");
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.getByRole("heading", { name: "Video 2" })).toBeInTheDocument();
    expect(catalog.state.edits).toEqual([]);
  });

  it.each([
    [403, "Only the author can change this video."],
    [404, "This video is not available."],
    [503, "Something went wrong. Try again in a moment."],
  ])("explains a %i and keeps the form open", async (status, message) => {
    const { user } = open(AUTHOR, { status });

    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText(message)).toBeInTheDocument(); // the player has an alert of its own in jsdom
    expect(screen.getByLabelText("Title")).toBeInTheDocument();
  });
});
