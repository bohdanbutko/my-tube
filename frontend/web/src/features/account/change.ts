import { accountClient } from "@/api/auth/account-client";
import { fieldErrors } from "@/api/validation-errors";

const FIELDS = ["new_email", "new_password"] as const;
type Field = (typeof FIELDS)[number];

export type ChangeResult =
  | { ok: true }
  | { ok: false; reason: "wrong-password" }
  | { ok: false; reason: "email-taken" }
  | { ok: false; reason: "invalid-input"; fields: Partial<Record<Field, string>> }
  | { ok: false; reason: "unavailable" };

function refusal(status: number, error: unknown): ChangeResult {
  if (status === 403) return { ok: false, reason: "wrong-password" };
  if (status === 409) return { ok: false, reason: "email-taken" };
  if (status === 422)
    return { ok: false, reason: "invalid-input", fields: fieldErrors(error, FIELDS) };
  return { ok: false, reason: "unavailable" };
}

export async function changeEmail(password: string, newEmail: string): Promise<ChangeResult> {
  try {
    const { response, error } = await accountClient.POST("/account/email", {
      body: { password, new_email: newEmail },
    });
    return response.ok ? { ok: true } : refusal(response.status, error);
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** On success auth has ended every session, this one too: the caller signs the user out. */
export async function changePassword(
  currentPassword: string,
  newPassword: string,
): Promise<ChangeResult> {
  try {
    const { response, error } = await accountClient.POST("/account/password", {
      body: { current_password: currentPassword, new_password: newPassword },
    });
    return response.ok ? { ok: true } : refusal(response.status, error);
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
