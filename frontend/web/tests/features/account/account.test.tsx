import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { server } from "../../mocks/server";

const passwordUrl = `${config.authUrl}/account/password`;
const emailUrl = `${config.authUrl}/account/email`;
const logout = `${config.authUrl}/logout`;

beforeEach(() => useSession.getState().setSignedIn("the-token"));

describe("changing the email", () => {
  it("sends the password and the new address with the access token, and says what happened", async () => {
    let sent: { body: unknown; authorization: string | null } | undefined;
    server.use(
      http.post(emailUrl, async ({ request }) => {
        sent = { body: await request.json(), authorization: request.headers.get("Authorization") };
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderApp("/account");

    await user.type(screen.getByLabelText("New email"), "ada@lovelace.test");
    await user.type(screen.getByLabelText("Password"), "my password");
    await user.click(screen.getByRole("button", { name: "Change email" }));

    expect(await screen.findByText(/your email is now ada@lovelace.test/i)).toBeInTheDocument();
    expect(sent).toEqual({
      body: { password: "my password", new_email: "ada@lovelace.test" },
      authorization: "Bearer the-token",
    });
  });

  it.each([
    [403, "The password is wrong."],
    [409, "An account with this email already exists."],
  ])("explains a %i", async (status, message) => {
    server.use(http.post(emailUrl, () => HttpResponse.json({ detail: "x" }, { status })));
    const { user } = renderApp("/account");

    await user.type(screen.getByLabelText("New email"), "grace@example.com");
    await user.type(screen.getByLabelText("Password"), "my password");
    await user.click(screen.getByRole("button", { name: "Change email" }));

    expect(await screen.findByText(message)).toBeInTheDocument();
  });
});

describe("changing the password", () => {
  it("signs the user out everywhere, because auth ended every session", async () => {
    server.use(
      http.post(passwordUrl, () => new HttpResponse(null, { status: 204 })),
      http.post(logout, () => new HttpResponse(null, { status: 204 })),
    );
    const { user, router } = renderApp("/account");

    await user.type(screen.getByLabelText("Current password"), "my password");
    await user.type(screen.getByLabelText("New password"), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Change password" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(useSession.getState().status).toBe("guest");
  });

  it("keeps the user signed in and says so when the current password is wrong", async () => {
    server.use(http.post(passwordUrl, () => HttpResponse.json({ detail: "x" }, { status: 403 })));
    const { user } = renderApp("/account");

    await user.type(screen.getByLabelText("Current password"), "wrong");
    await user.type(screen.getByLabelText("New password"), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Change password" }));

    expect(await screen.findByText("The current password is wrong.")).toBeInTheDocument();
    expect(useSession.getState().status).toBe("signed-in");
  });

  it("does not ask auth about a new password that is too short", async () => {
    let asked = 0;
    server.use(
      http.post(passwordUrl, () => ((asked += 1), new HttpResponse(null, { status: 204 }))),
    );
    const { user } = renderApp("/account");

    await user.type(screen.getByLabelText("Current password"), "my password");
    await user.type(screen.getByLabelText("New password"), "short");
    await user.click(screen.getByRole("button", { name: "Change password" }));

    expect(await screen.findByText("Use 8 to 128 characters.")).toBeInTheDocument();
    expect(asked).toBe(0);
  });
});
