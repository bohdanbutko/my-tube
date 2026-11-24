import { expect, test } from "@playwright/test";

test("a signed-in user uploads a video in parts straight to the storage", async ({ page }) => {
  const email = `e2e-upload-${Date.now()}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();

  await page.getByRole("link", { name: "Upload", exact: true }).click();
  await page.getByLabel("Title").fill("Cats on a roof");
  // 20 MB: two parts of the 16 MiB the service chooses, both sent by the browser to the storage with its own CORS rule
  await page.getByLabel("Video file").setInputFiles({
    name: "cats.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.alloc(20_000_000),
  });
  await page.getByRole("button", { name: "Upload" }).click();

  await expect(page.getByText("Your video is uploaded.")).toBeVisible({ timeout: 30_000 });
});
