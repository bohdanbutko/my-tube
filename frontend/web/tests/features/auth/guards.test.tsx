import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { config } from "@/config";
import { useSession } from "@/features/auth/session-store";

import { renderApp } from "../../helpers/render";
import { server } from "../../mocks/server";

describe("who may see which page", () => {
  it("waits for the answer of auth before it decides, then sends a guest from the account to the sign-in page", async () => {
    const { router } = renderApp("/account"); // the session is still loading
    expect(router.state.location.pathname).toBe("/account");
    expect(screen.queryByRole("heading", { name: "Account" })).not.toBeInTheDocument();

    useSession.getState().setGuest();

    // the page itself, not the address in the router: React shows it a moment after the router has moved
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });

  it("sends a signed-in user away from the sign-in page", async () => {
    useSession.getState().setSignedIn("t");

    const { router } = renderApp("/login");

    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  });

  it("signs out: tells auth, forgets the user, and shows the visitor's home page", async () => {
    useSession.getState().setSignedIn("t");
    let told = false;
    server.use(
      http.post(
        `${config.authUrl}/logout`,
        () => ((told = true), new HttpResponse(null, { status: 204 })),
      ),
    );
    const { user, router } = renderApp("/account");

    await user.click(await screen.findByRole("button", { name: "Sign out" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(told).toBe(true);
    expect(useSession.getState().status).toBe("guest");
  });

  it("offers a guest the pages to sign in and to sign up on the home page", () => {
    useSession.getState().setGuest();

    renderApp("/");

    expect(screen.getByRole("link", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create account" })).toBeInTheDocument();
  });
});
