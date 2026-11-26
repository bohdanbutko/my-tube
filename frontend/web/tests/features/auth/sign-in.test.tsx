import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { fakeCatalog } from "../../mocks/catalog";
import { server } from "../../mocks/server";

const login = `${config.authUrl}/login`;
const token = { access_token: "t", token_type: "Bearer", expires_in: 900 };

beforeEach(() => useSession.getState().setGuest()); // the application has asked auth already: nobody is signed in

describe("the sign-in page", () => {
  it("asks for the email first, checks it without asking auth, and only then shows the password", async () => {
    let asked = 0;
    server.use(http.post(login, () => ((asked += 1), HttpResponse.json(token))));
    const { user } = renderApp("/login");
    expect(screen.getByLabelText("Password")).not.toBeVisible();
    expect(screen.getByLabelText("Password").closest("[inert]")).not.toBeNull(); // Tab must not reach it

    await user.type(screen.getByLabelText("Email"), "not-an-email");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).not.toBeVisible();

    await user.clear(screen.getByLabelText("Email"));
    await user.type(screen.getByLabelText("Email"), "ada@example");
    expect(screen.getByLabelText("Password").closest("[inert]")).not.toBeNull(); // not an address yet
    await user.type(screen.getByLabelText("Email"), ".co");

    await waitFor(() => expect(screen.getByLabelText("Password")).toBeVisible());
    expect(screen.getByLabelText("Email")).toHaveFocus(); // the user is still typing the email
    await user.keyboard("{Enter}");
    expect(screen.getByLabelText("Password")).toHaveFocus();
    expect(asked).toBe(0); // an answer about the email alone would tell which accounts exist
  });

  it("signs in and lands on the feed", async () => {
    server.use(
      http.post(login, () => HttpResponse.json(token)),
      ...fakeCatalog([]).handlers,
    );
    const { user, router } = renderApp("/login");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await waitFor(() => expect(screen.getByLabelText("Password")).toBeVisible());
    await user.type(screen.getByLabelText("Password"), "correct horse battery{Enter}");

    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
    expect(useSession.getState().status).toBe("signed-in");
    expect(await screen.findByRole("heading", { name: "Latest videos" })).toBeInTheDocument();
  });

  it("says once that the email or the password is wrong, keeps the email, and clears the password", async () => {
    server.use(
      http.post(login, () =>
        HttpResponse.json({ detail: "Invalid email or password" }, { status: 401 }),
      ),
    );
    const { user } = renderApp("/login");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await waitFor(() => expect(screen.getByLabelText("Password")).toBeVisible());
    await user.type(screen.getByLabelText("Password"), "wrong password here{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
    expect(screen.getByLabelText("Email")).toHaveValue("ada@example.com");
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(screen.getByLabelText("Password")).toHaveFocus();
  });

  it("tells the user to wait when auth refuses for too many attempts, and does not call the password wrong", async () => {
    server.use(
      http.post(login, () =>
        HttpResponse.json(
          { detail: "Too many attempts, try again later" },
          { status: 429, headers: { "Retry-After": "900" } },
        ),
      ),
    );
    const { user } = renderApp("/login");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await waitFor(() => expect(screen.getByLabelText("Password")).toBeVisible());
    await user.type(screen.getByLabelText("Password"), "correct horse battery{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Too many attempts. Try again in a few minutes.",
    );
  });

  it("asks to try again when auth cannot be reached", async () => {
    server.use(http.post(login, () => new HttpResponse(null, { status: 500 })));
    const { user } = renderApp("/login");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await waitFor(() => expect(screen.getByLabelText("Password")).toBeVisible());
    await user.type(screen.getByLabelText("Password"), "correct horse battery{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Something went wrong. Try again in a moment.",
    );
  });

  it("leads to the sign-up page", async () => {
    const { user, router } = renderApp("/login");

    await user.click(screen.getByRole("link", { name: "Create your account" }));

    expect(router.state.location.pathname).toBe("/signup");
  });
});
