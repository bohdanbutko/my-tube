import { expect, test } from "@playwright/test";

const password = "correct horse battery";
// the smallest PNG there is: one transparent pixel
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

test("a user names themselves, writes about themselves and sets a picture", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`e2e-profile-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();
  await page.getByRole("link", { name: "Account" }).click();

  // the profile is made from the event of the sign-up, a moment after it
  await expect(page.getByLabel("Name")).toHaveValue(/^user-[0-9a-f]{6}$/, { timeout: 30_000 });
  await page.getByLabel("Name").fill("Ada Lovelace");
  await page.getByLabel("About you").fill("I write about engines.");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();

  await page.getByLabel("Change picture").setInputFiles({
    name: "me.png",
    mimeType: "image/png",
    buffer: PNG,
  });
  await expect(page.getByText("Picture updated.")).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Name")).toHaveValue("Ada Lovelace");
  await expect(page.getByLabel("About you")).toHaveValue("I write about engines.");
  await page.goto("/");
  await expect(page.locator('a[href="/account"] img')).toBeVisible(); // the picture came back through the streaming service
});
