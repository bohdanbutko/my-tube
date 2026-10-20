import { authClient } from "@/api/auth/client";
import type { components } from "@/api/auth/schema";
import { queryClient } from "@/lib/query-client";

import { useSession } from "./session-store";

type Field = "email" | "password";

export type AuthResult =
  | { ok: true }
  | { ok: false; reason: "invalid-credentials" }
  | { ok: false; reason: "email-taken" }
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
    const { data } = await authClient.POST("/refresh");
    if (data) {
      useSession.getState().setSignedIn(data.access_token);
      return true;
    }
  } catch {
    // auth cannot be reached: nobody can be signed in
  }
  useSession.getState().setGuest();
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
  try {
    await authClient.POST("/logout");
  } catch {
    // the cookie stays until it expires, but here the user is logged out all the same
  }
  useSession.getState().setGuest();
  queryClient.clear();
}

function refusal(status: number, error: unknown): AuthResult {
  if (status === 401) return { ok: false, reason: "invalid-credentials" };
  if (status === 409) return { ok: false, reason: "email-taken" };
  if (status === 422) return { ok: false, reason: "invalid-input", fields: fieldsOf(error) };
  return { ok: false, reason: "unavailable" };
}

/** The 422 of the services names the field in `loc` (["body", "email"]) and says what is wrong in `msg`. */
function fieldsOf(error: unknown): Partial<Record<Field, string>> {
  const { detail } = (error ?? {}) as Partial<components["schemas"]["HTTPValidationError"]>;
  const fields: Partial<Record<Field, string>> = {};
  for (const problem of detail ?? []) {
    const name = problem.loc[1];
    if (name === "email" || name === "password") fields[name] ??= problem.msg;
  }
  return fields;
}
