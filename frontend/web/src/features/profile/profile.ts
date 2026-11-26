import { userClient } from "@/api/user/client";
import type { components } from "@/api/user/schema";

export type Profile = components["schemas"]["ProfileResponse"];
export type SaveResult = "saved" | "invalid" | "unavailable";

/** The profile of a user, or null when nobody made one (the sign-up event of a new user may be a moment behind). */
export async function fetchProfile(userId: string): Promise<Profile | null> {
  const { data, response } = await userClient.GET("/profiles/{user_id}", {
    params: { path: { user_id: userId } },
  });
  if (data) return data;
  if (response.status === 404) return null;
  throw new Error(`the profile cannot be had: ${response.status}`);
}

/** Sets the name and the bio of the profile of the signed-in user. */
export async function saveProfile(displayName: string, bio: string): Promise<SaveResult> {
  try {
    const { response } = await userClient.PUT("/profile", {
      body: { display_name: displayName, bio },
    });
    if (response.ok) return "saved";
    return response.status === 422 ? "invalid" : "unavailable";
  } catch {
    return "unavailable";
  }
}
