import { videoStreamingClient } from "./client";

/**
 * A file of the player (a preview, for one) as bytes. A picture in `<img src>` cannot send the `Authorization` header,
 * so the page fetches the file with the token and shows what it got (decision 0039).
 */
export async function fetchFile(bucket: string, key: string): Promise<Blob> {
  const { data, response } = await videoStreamingClient.GET(`/files/${bucket}/${key}`, {
    parseAs: "blob",
  });
  if (data === undefined) throw new Error(`the file is not there: ${response.status}`);
  return data;
}
