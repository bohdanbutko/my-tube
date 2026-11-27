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

/** What a user picks in the file dialog: a path, or a file made in the test. */
export type Pick = string | { name: string; mimeType: string; buffer: Buffer };

/** Uploads a video (the short test video unless told otherwise) from "my videos" and waits until its tile says "Processing". */
export async function upload(
  page: Page,
  title: string,
  file: Pick = "fixtures/short.mp4",
): Promise<void> {
  await page.getByRole("link", { name: "My videos" }).click();
  await page.getByRole("button", { name: "Upload a video" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Title").fill(title);
  await dialog.getByLabel("Video file").setInputFiles(file);
  await dialog.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByText("Processing")).toBeVisible({ timeout: 30_000 });
}
