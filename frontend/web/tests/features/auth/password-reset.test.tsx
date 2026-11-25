import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { server } from "../../mocks/server";

const request = `${config.authUrl}/password-reset`;
const confirm = `${config.authUrl}/password-reset/confirm`;

beforeEach(() => useSession.getState().setGuest());

describe("asking for a link", () => {
  it("is reachable from the sign-in page", async () => {
    renderApp("/login");

    expect(screen.getByRole("link", { name: "Forgot password?" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });

  it("says the same thing whatever the email, because auth does", async () => {
    server.use(http.post(request, () => new HttpResponse(null, { status: 202 })));
    const { user } = renderApp("/forgot-password");

    await user.type(screen.getByLabelText("Email"), "anybody@example.com");
    await user.click(screen.getByRole("button", { name: "Send the link" }));

    expect(await screen.findByText(/if this email is registered/i)).toBeInTheDocument();
  });

  it("does not ask auth about something that is not an email", async () => {
    let asked = 0;
    server.use(http.post(request, () => ((asked += 1), new HttpResponse(null, { status: 202 }))));
    const { user } = renderApp("/forgot-password");

    await user.type(screen.getByLabelText("Email"), "not-an-email");
    await user.click(screen.getByRole("button", { name: "Send the link" }));

    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(asked).toBe(0);
  });

  it("says so when auth cannot be reached", async () => {
    server.use(http.post(request, () => HttpResponse.error()));
    const { user } = renderApp("/forgot-password");

    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await user.click(screen.getByRole("button", { name: "Send the link" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong");
  });
});

describe("setting a new password with the link", () => {
  it("sends the secret of the link with the new password and then points to sign-in", async () => {
    let sent: unknown;
    server.use(
      http.post(confirm, async ({ request: incoming }) => {
        sent = await incoming.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderApp("/reset-password?token=the-secret");

    await user.type(screen.getByLabelText("New password"), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Set the password" }));

    expect(await screen.findByText(/your password is changed/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
    expect(sent).toEqual({ token: "the-secret", new_password: "a brand new password" });
  });

  it("does not ask auth about a password that is too short", async () => {
    let asked = 0;
    server.use(http.post(confirm, () => ((asked += 1), new HttpResponse(null, { status: 204 }))));
    const { user } = renderApp("/reset-password?token=the-secret");

    await user.type(screen.getByLabelText("New password"), "short");
    await user.click(screen.getByRole("button", { name: "Set the password" }));

    expect(await screen.findByText("Use 8 to 128 characters.")).toBeInTheDocument();
    expect(asked).toBe(0);
  });

  it("tells a link that is used, old, or made up from one that works, and offers a new one", async () => {
    server.use(
      http.post(confirm, () => HttpResponse.json({ detail: "the link" }, { status: 400 })),
    );
    const { user } = renderApp("/reset-password?token=old");

    await user.type(screen.getByLabelText("New password"), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Set the password" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/not valid or has expired/i);
    expect(screen.getByRole("link", { name: "Ask for a new link" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });

  it("does not show the form at all when the address has no secret in it", () => {
    renderApp("/reset-password");

    expect(screen.queryByLabelText("New password")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ask for a new link" })).toBeInTheDocument();
  });
});
