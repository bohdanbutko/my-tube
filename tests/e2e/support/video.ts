import { expect, type Page } from "@playwright/test";

export const PASSWORD = "correct horse battery";

/** A new user who is signed in. */
export async function signUp(page: Page, name: string): Promise<string> {
  const email = `e2e-${name}-${Date.now()}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();
  return email;
}

/** Uploads the short test video and goes to "my videos". */
export async function upload(page: Page, title: string): Promise<void> {
  await page.getByRole("link", { name: "Upload", exact: true }).click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Video file").setInputFiles("fixtures/short.mp4");
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(page.getByText("Your video is uploaded.")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Go to my videos" }).click();
}
