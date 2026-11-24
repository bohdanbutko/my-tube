import { expect, test } from "@playwright/test";

const password = "correct horse battery";

test("a user signs up, keeps the session over a reload, signs out, and signs in again", async ({
  page,
}) => {
  const email = `e2e-${Date.now()}@example.com`; // an address nobody has used: the stack keeps its data between runs

  await page.goto("/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();

  // after a reload the token is gone from memory: only the refresh cookie brings the session back
  await page.reload();
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();

  await page.getByRole("link", { name: "Account" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("not the password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password.");

  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();
});
