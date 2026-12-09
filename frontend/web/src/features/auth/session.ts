import { authClient } from "@/api/auth/client";
import { fieldErrors } from "@/api/validation-errors";
import { discardUnsent, usePending } from "@/features/upload/pending-uploads";
import { forgetUploads } from "@/features/upload/upload-record";
import { forgetPreferences } from "@/features/videos/player-preferences";
import { queryClient } from "@/lib/query-client";

import { useSession } from "./session-store";

const FIELDS = ["email", "password"] as const;
type Field = (typeof FIELDS)[number];

export type AuthResult =
  | { ok: true }
  | { ok: false; reason: "invalid-credentials" }
  | { ok: false; reason: "email-taken" }
  | { ok: false; reason: "too-many-attempts" }
  | { ok: false; reason: "invalid-input"; fields: Partial<Record<Field, string>> }
  | { ok: false; reason: "unavailable" };

let renewing: Promise<boolean> | null = null;

/**
 * Asks auth for a new access token with the refresh cookie. Several callers at the same moment (React StrictMode
 * starts the session twice; a page makes several requests that all got a 401) share one request.
 */
export function refreshSession(): Promise<boolean> {
  renewing ??= renew().finally(() => {
    renewing = null;
  });
  return renewing;
}

async function renew(): Promise<boolean> {
  try {
    const { data, response } = await authClient.POST("/refresh");
    if (data) {
      useSession.getState().setSignedIn(data.access_token);
      return true;
    }
    if (response.status === 401) {
      useSession.getState().setGuest(); // the cookie is no good: that is an answer
      return false;
    }
  } catch {
    // no answer: see below
  }
  // The network dropped, auth is down, or it asked to wait: that says nothing about the cookie, and a user who is signed in
  // stays so (the next request tries again). Only a start with no answer has no user to keep.
  if (useSession.getState().status !== "signed-in") useSession.getState().setGuest();
  return false;
}

/** Called once when the application starts: after a reload the token is gone from memory, the cookie is not. */
export async function startSession(): Promise<void> {
  await refreshSession();
}

export async function logIn(email: string, password: string): Promise<AuthResult> {
  try {
    const { data, error, response } = await authClient.POST("/login", {
      body: { email, password },
    });
    if (data) {
      useSession.getState().setSignedIn(data.access_token);
      return { ok: true };
    }
    return refusal(response.status, error);
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export async function signUp(email: string, password: string): Promise<AuthResult> {
  try {
    const { error, response } = await authClient.POST("/accounts", { body: { email, password } });
    if (response.ok) {
      return logIn(email, password); // sign-up gives no token: the new user logs in with the same credentials
    }
    return refusal(response.status, error);
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export async function logOut(): Promise<void> {
  // Before the token goes: an upload that was not sent would count against the quota of the account for two days, and
  // after the log-out this browser can no longer go on with it.
  await discardUnsent();
  try {
    await authClient.POST("/logout");
  } catch {
    // the cookie stays until it expires, but here the user is logged out all the same
  }
  useSession.getState().setGuest();
  queryClient.clear();
  // What the browser kept for the user stays on a shared computer after the log-out unless it is removed here.
  usePending.getState().clear();
  forgetUploads();
  forgetPreferences();
}

function refusal(status: number, error: unknown): AuthResult {
  if (status === 401) return { ok: false, reason: "invalid-credentials" };
  if (status === 409) return { ok: false, reason: "email-taken" };
  if (status === 429) return { ok: false, reason: "too-many-attempts" };
  if (status === 422)
    return { ok: false, reason: "invalid-input", fields: fieldErrors(error, FIELDS) };
  return { ok: false, reason: "unavailable" };
}
