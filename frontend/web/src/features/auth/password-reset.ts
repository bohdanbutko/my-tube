import { authClient } from "@/api/auth/client";

/** Auth answers 202 for every email, so there is nothing to tell apart: it is sent, or auth cannot be reached. */
export async function requestPasswordReset(email: string): Promise<"sent" | "unavailable"> {
  try {
    const { response } = await authClient.POST("/password-reset", { body: { email } });
    return response.ok ? "sent" : "unavailable";
  } catch {
    return "unavailable";
  }
}

export type ResetResult = "done" | "invalid-link" | "invalid-password" | "unavailable";

export async function resetPassword(token: string, newPassword: string): Promise<ResetResult> {
  try {
    const { response } = await authClient.POST("/password-reset/confirm", {
      body: { token, new_password: newPassword },
    });
    if (response.ok) return "done";
    if (response.status === 400) return "invalid-link";
    if (response.status === 422) return "invalid-password";
    return "unavailable";
  } catch {
    return "unavailable";
  }
}
