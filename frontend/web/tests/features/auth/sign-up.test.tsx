import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { server } from "../../mocks/server";

const accounts = `${config.authUrl}/accounts`;
const login = `${config.authUrl}/login`;
const token = { access_token: "t", token_type: "Bearer", expires_in: 900 };

beforeEach(() => useSession.getState().setGuest());

describe("the sign-up page", () => {
  it("shows what the password needs and ticks it off while the user types", async () => {
    const { user } = renderApp("/signup");
    const requirement = () => screen.getByRole("listitem", { name: /at least 8 characters/i });
    expect(requirement()).toHaveTextContent("Not met");

    await user.type(screen.getByLabelText("Password"), "short");
    expect(requirement()).toHaveTextContent("Not met");

    await user.type(screen.getByLabelText("Password"), "er than that");
    expect(requirement()).toHaveTextContent("Met");
  });

  it("creates the account, signs in, and lands on the home page", async () => {
    server.use(
      http.post(accounts, () => HttpResponse.json({ id: "0191-ada" }, { status: 201 })),
      http.post(login, () => HttpResponse.json(token)),
    );
    const { user, router } = renderApp("/signup");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
    expect(useSession.getState().status).toBe("signed-in");
  });

  it("does not ask auth about a password that is too short", async () => {
    let asked = 0;
    server.use(http.post(accounts, () => ((asked += 1), HttpResponse.json({}, { status: 201 }))));
    const { user } = renderApp("/signup");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await user.type(screen.getByLabelText("Password"), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("Use 8 to 128 characters.")).toBeInTheDocument();
    expect(asked).toBe(0);
  });

  it("says under the email field that the email is taken", async () => {
    server.use(
      http.post(accounts, () =>
        HttpResponse.json({ detail: "The email is already registered" }, { status: 409 }),
      ),
    );
    const { user } = renderApp("/signup");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("An account with this email already exists."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription(
      "An account with this email already exists.",
    );
  });

  it("shows under a field what the service says is wrong with it", async () => {
    server.use(
      http.post(accounts, () =>
        HttpResponse.json(
          {
            detail: [
              { loc: ["body", "email"], msg: "not a valid email address", type: "invalid_email" },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    const { user } = renderApp("/signup");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await user.type(screen.getByLabelText("Password"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("not a valid email address")).toBeInTheDocument();
  });
});
