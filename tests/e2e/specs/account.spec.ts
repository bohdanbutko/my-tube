import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const MAILPIT = "http://localhost:8025";
const password = "correct horse battery";
const newPassword = "an even better password";

async function signUp(page: Page, email: string): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();
}

async function signIn(page: Page, email: string, pass: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(pass);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** The link of the newest "set a new password" email to `address`, as the user finds it in the mailbox. */
async function linkInMailbox(request: APIRequestContext, address: string): Promise<string> {
  let link = "";
  await expect(async () => {
    const search = await request.get(`${MAILPIT}/api/v1/search`, {
      params: { query: `to:${address}` },
    });
    const { messages } = (await search.json()) as { messages: { ID: string }[] };
    expect(messages.length).toBeGreaterThan(0);
    const mail = await request.get(`${MAILPIT}/api/v1/message/${messages[0]?.ID}`);
    const { Text } = (await mail.json()) as { Text: string };
    link = /http:\/\/\S+\/reset-password\?token=\S+/.exec(Text)?.[0] ?? "";
    expect(link).not.toBe("");
  }).toPass({ timeout: 30_000 });
  return link;
}

test("a user who forgot the password gets a link by email and sets a new one", async ({
  page,
  request,
}) => {
  const email = `e2e-forgot-${Date.now()}@example.com`;
  await signUp(page, email);
  await page.getByRole("link", { name: "Account" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();

  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible(); // the sign-in page has an Email field too
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send the link" }).click();
  await expect(page.getByText(/if this email is registered/i)).toBeVisible();

  await page.goto(await linkInMailbox(request, email));
  await page.getByLabel("New password").fill(newPassword);
  await page.getByRole("button", { name: "Set the password" }).click();
  await expect(page.getByText(/your password is changed/i)).toBeVisible();

  // the link works once
  await page.goto(await linkInMailbox(request, email));
  await page.getByLabel("New password").fill("one more password");
  await page.getByRole("button", { name: "Set the password" }).click();
  await expect(page.getByRole("alert")).toContainText("not valid or has expired");

  await signIn(page, email, password);
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password.");
  await signIn(page, email, newPassword);
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();
});

test("a user changes the email and then the password of the account", async ({ page }) => {
  const email = `e2e-change-${Date.now()}@example.com`;
  const newEmail = `e2e-changed-${Date.now()}@example.com`;
  await signUp(page, email);

  await page.getByRole("link", { name: "Account" }).click();
  await page.getByLabel("New email").fill(newEmail);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Change email" }).click();
  await expect(page.getByText(`Your email is now ${newEmail}`)).toBeVisible();

  await page.getByLabel("Current password").fill(password);
  await page.getByLabel("New password").fill(newPassword);
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page).toHaveURL(/\/login$/); // every session ended, this one too

  await signIn(page, email, newPassword);
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password."); // the old email is gone
  await signIn(page, newEmail, newPassword);
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();
});
