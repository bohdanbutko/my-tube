import { expect, test } from "@playwright/test";

import { signUp, upload } from "../support/video";

test("a signed-in user uploads a video in parts straight to the storage", async ({ page }) => {
  await signUp(page, "upload");

  // 20 MB: two parts of the 16 MiB the service chooses, both sent by the browser to the storage with its own CORS rule
  await upload(page, "Cats on a roof", {
    name: "cats.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.alloc(20_000_000),
  });

  await expect(page.getByText("Cats on a roof").first()).toBeVisible();
});
