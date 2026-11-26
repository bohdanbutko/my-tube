import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";
import { PROFILE_POLL_MS } from "@/features/profile/use-profile";

import { renderApp } from "../../helpers/render";
import { AUTHOR, fakeCatalog, fakeStreaming, feedItem, tokenOf } from "../../mocks/catalog";
import { fakeUsers, profileOf, STORAGE } from "../../mocks/profiles";
import { server } from "../../mocks/server";

const ME = AUTHOR;

function signIn(...extra: Parameters<typeof server.use>) {
  useSession.getState().setSignedIn(tokenOf(ME));
  server.use(...extra);
}

describe("the profile on the account page", () => {
  it("shows the name and the bio of the user, and saves new ones with the access token", async () => {
    const users = fakeUsers(ME, [profileOf(ME, { display_name: "Ada", bio: "Maths." })]);
    signIn(...users.handlers);
    const { user } = renderApp("/account");

    const name = await screen.findByDisplayValue("Ada");
    expect(screen.getByDisplayValue("Maths.")).toBeInTheDocument();
    await user.clear(name);
    await user.type(name, "Ada Lovelace");
    await user.click(screen.getByRole("button", { name: "Save profile" }));

    expect(await screen.findByText("Profile saved.")).toBeInTheDocument();
    expect(users.state.saved).toEqual([
      {
        authorization: `Bearer ${tokenOf(ME)}`,
        body: { display_name: "Ada Lovelace", bio: "Maths." },
      },
    ]);
  });

  it("waits for the profile that the sign-up has not made yet, and shows it when it is there", async () => {
    const users = fakeUsers(ME, [profileOf(ME, { display_name: "Ada" })]);
    let asked = 0;
    signIn(
      http.get(`${config.userUrl}/profiles/${ME}`, () =>
        ++asked === 1
          ? HttpResponse.json({ detail: "not yet" }, { status: 404 })
          : HttpResponse.json(profileOf(ME, { display_name: "user-abcdef" })),
      ),
      ...users.handlers,
    );
    renderApp("/account");

    expect(await screen.findByLabelText("Name")).toHaveValue("");
    expect(
      await screen.findByDisplayValue("user-abcdef", {}, { timeout: PROFILE_POLL_MS * 2 }),
    ).toBeInTheDocument();
  });

  it("does not send a blank name", async () => {
    const users = fakeUsers(ME, [profileOf(ME, { display_name: "Ada" })]);
    signIn(...users.handlers);
    const { user } = renderApp("/account");

    await user.clear(await screen.findByDisplayValue("Ada"));
    await user.click(screen.getByRole("button", { name: "Save profile" }));

    expect(await screen.findByText("A name has 1 to 50 characters.")).toBeInTheDocument();
    expect(users.state.saved).toEqual([]);
  });
});

describe("the avatar", () => {
  const picture = (type = "image/png", bytes = 1000) =>
    new File([new Uint8Array(bytes)], "me.png", { type });

  it("goes to the storage with the URL the service gave, and is confirmed", async () => {
    const users = fakeUsers(ME, [profileOf(ME, { display_name: "Ada" })]);
    signIn(...users.handlers, ...fakeStreaming().handlers);
    const { user } = renderApp("/account");
    await screen.findByDisplayValue("Ada");

    await user.upload(screen.getByLabelText("Change picture"), picture());

    expect(await screen.findByText("Picture updated.")).toBeInTheDocument();
    expect(users.state.started).toEqual([{ content_type: "image/png", size: 1000 }]);
    expect(users.state.uploaded).toEqual([
      { url: `${STORAGE}/avatars/${ME}/picture`, contentType: "image/png", size: 1000 },
    ]);
    expect(users.state.confirmed).toEqual([{ key: `${ME}/picture` }]);
  });

  it.each([
    ["a kind that is not allowed", "text/html", 1000],
    ["a file that is too big", "image/png", 3 * 1024 * 1024],
  ])("is not even asked about for %s", async (_name, type, bytes) => {
    const users = fakeUsers(ME, [profileOf(ME, { display_name: "Ada" })]);
    signIn(...users.handlers);
    renderApp("/account");
    await screen.findByDisplayValue("Ada");

    // the file chooser filters by `accept`, a dropped or pasted file is not filtered
    fireEvent.change(screen.getByLabelText("Change picture"), {
      target: { files: [picture(type, bytes)] },
    });

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Choose a JPEG, PNG or WebP picture of up to 2 MB.",
    );
    expect(users.state.started).toEqual([]);
  });

  it("says so when the service refuses, and sets nothing", async () => {
    const users = fakeUsers(ME, [profileOf(ME, { display_name: "Ada" })], 503);
    signIn(...users.handlers);
    const { user } = renderApp("/account");
    await screen.findByDisplayValue("Ada");

    await user.upload(screen.getByLabelText("Change picture"), picture());

    expect(await screen.findByRole("alert")).toHaveTextContent("The picture was not saved");
    expect(users.state.uploaded).toEqual([]);
    expect(users.state.confirmed).toEqual([]);
  });
});

describe("where the profile is shown", () => {
  it("puts the avatar of the user, fetched with the token, in the header", async () => {
    const users = fakeUsers(ME, [
      profileOf(ME, { avatar: { bucket: "avatars", key: `${ME}/picture` } }),
    ]);
    const streaming = fakeStreaming();
    signIn(...users.handlers, ...streaming.handlers, ...fakeCatalog([feedItem(1)]).handlers);

    renderApp("/");

    const link = await screen.findByRole("link", { name: "Account" });
    await waitFor(() =>
      expect(within(link).getByRole("presentation")).toHaveAttribute("src", "blob:preview"),
    );
    expect(streaming.state.keys).toContain(`/files/avatars/${ME}/picture`);
  });

  it("shows the name of the author on the page of a video", async () => {
    const users = fakeUsers(ME, [profileOf(AUTHOR, { display_name: "Ada Lovelace" })]);
    signIn(...users.handlers, ...fakeCatalog([feedItem(1)]).handlers, ...fakeStreaming().handlers);

    renderApp(`/videos/${feedItem(1).video_id}`);

    expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument();
  });
});
