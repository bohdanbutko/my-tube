/**
 * The account an access token belongs to: its `sub`. The page uses it to know which videos are the user's own (to offer
 * an edit); the services check the token again on every request, so this is a convenience, not a permission.
 */
export function userIdOf(token: string | null): string | null {
  const payload = token?.split(".")[1];
  if (!payload) return null;
  try {
    const base64 = payload.replaceAll("-", "+").replaceAll("_", "/");
    const claims: unknown = JSON.parse(atob(base64));
    const subject =
      typeof claims === "object" && claims !== null ? (claims as { sub?: unknown }).sub : null;
    return typeof subject === "string" && subject !== "" ? subject : null;
  } catch {
    return null; // not a token
  }
}
