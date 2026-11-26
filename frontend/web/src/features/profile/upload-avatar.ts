import { userClient } from "@/api/user/client";

export const AVATAR_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const AVATAR_MAX_BYTES = 2 * 1024 * 1024;

export type AvatarResult = "set" | "not-allowed" | "unavailable";

/**
 * Sets the picture as the avatar: the service gives a URL for exactly this file, the browser sends the file to the
 * storage with it, and the service is told it is there (decision 0042). A file the service would refuse is not even
 * offered to it.
 */
export async function uploadAvatar(file: File): Promise<AvatarResult> {
  if (!AVATAR_TYPES.includes(file.type) || file.size > AVATAR_MAX_BYTES) return "not-allowed";
  try {
    const started = await userClient.POST("/profile/avatar", {
      body: { content_type: file.type, size: file.size },
    });
    if (!started.data) return started.response.status === 422 ? "not-allowed" : "unavailable";
    const { key, url, headers } = started.data;

    const sent = await fetch(url, { method: "PUT", headers, body: file });
    if (!sent.ok) return "unavailable";

    const confirmed = await userClient.POST("/profile/avatar/confirm", { body: { key } });
    return confirmed.response.ok ? "set" : "unavailable";
  } catch {
    return "unavailable";
  }
}
