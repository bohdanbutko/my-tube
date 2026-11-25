import { accountVideoCatalogClient } from "@/api/video-catalog/client";

export type SaveResult = "saved" | "not-the-author" | "not-found" | "invalid" | "unavailable";

/** Sets the title and the description of a video (only its author may; the catalog says no to anybody else). */
export async function saveDetails(
  videoId: string,
  title: string,
  description: string,
): Promise<SaveResult> {
  try {
    const { response } = await accountVideoCatalogClient.PUT("/videos/{video_id}/details", {
      params: { path: { video_id: videoId } },
      body: { title, description },
    });
    if (response.ok) return "saved";
    if (response.status === 403) return "not-the-author";
    if (response.status === 404) return "not-found";
    if (response.status === 422) return "invalid";
    return "unavailable";
  } catch {
    return "unavailable";
  }
}
