import { expect, test, type APIRequestContext, type Browser, type Page } from "@playwright/test";

import { signUp, upload } from "../support/video";

const AUTH = "http://localhost:8000";
const MAILPIT = "http://localhost:8025";
const WEB = "http://localhost:5173";

/** A second person with a browser of their own. */
async function anotherPerson(browser: Browser, name: string) {
  const context = await browser.newContext({ baseURL: WEB });
  const page = await context.newPage();
  const email = await signUp(page, name);
  return { context, page, email };
}

async function subjectsTo(request: APIRequestContext, address: string): Promise<string[]> {
  const search = await request.get(`${MAILPIT}/api/v1/search`, {
    params: { query: `to:${address}` },
  });
  const { messages } = (await search.json()) as { messages: { Subject: string }[] };
  return messages.map((message) => message.Subject);
}

async function nameYourself(page: Page, name: string): Promise<void> {
  await page.getByRole("link", { name: "Account" }).click();
  // the profile is made from the event of the sign-up, a moment after it
  await expect(page.getByLabel("Name")).toHaveValue(/^user-[0-9a-f]{6}$/, { timeout: 30_000 });
  await page.getByLabel("Name").fill(name);
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();
  await page.goto("/");
}

// Two people share one catalog: what one of them makes, the other finds, plays, and cannot change.
test("a video of one user is found and played by another, who cannot change it and is not told about it", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(180_000);
  const title = `Shared ${Date.now()}`;
  const ada = await signUp(page, "ada");
  await nameYourself(page, "Ada Lovelace");
  await upload(page, title);
  await expect(page.getByRole("status")).toContainText(`Your video "${title}" is ready`, {
    timeout: 120_000,
  });

  const grace = await anotherPerson(browser, "grace");
  try {
    const card = grace.page.getByRole("link", { name: new RegExp(title) });
    await expect(async () => {
      await grace.page.goto("/");
      await expect(card).toBeVisible({ timeout: 2_000 });
    }).toPass({ timeout: 100_000, intervals: [3_000] });
    await card.click();

    // the page shows who made the video, plays it for somebody else, and offers no way to change it
    await expect(grace.page.getByRole("heading", { name: title })).toBeVisible();
    await expect(grace.page.getByText("Ada Lovelace")).toBeVisible();
    await expect(grace.page.getByRole("button", { name: "Edit" })).toHaveCount(0);
    const player = grace.page.getByLabel(title, { exact: true });
    await player.evaluate((video: HTMLVideoElement) => {
      video.muted = true;
      return video.play();
    });
    await expect
      .poll(() => player.evaluate((video: HTMLVideoElement) => video.currentTime))
      .toBeGreaterThan(0);

    // it is not in the list of her videos, and she is told nothing about it
    await grace.page.getByRole("link", { name: "My videos" }).click();
    await expect(grace.page.getByRole("link", { name: new RegExp(title) })).toHaveCount(0);
    expect(await subjectsTo(request, grace.email)).toEqual([]);
    expect(await subjectsTo(request, ada)).toEqual([`Your video "${title}" is ready`]);

    // what Ada changes, Grace sees
    await page.goto("/");
    await page.getByRole("link", { name: new RegExp(title) }).click();
    await page.getByRole("button", { name: "Edit" }).click();
    await page.getByLabel("Title").fill(`${title} (new)`);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("heading", { name: `${title} (new)` })).toBeVisible();
    await grace.page.goto("/");
    await expect(
      grace.page.getByRole("link", { name: new RegExp(`${title} \\(new\\)`) }),
    ).toBeVisible();
  } finally {
    await grace.context.close();
  }
});

// A file that is not a video must end as a clear failure for its author and as nothing for anybody else.
test("a file that is not a video fails with a reason, an email and a toast, and never reaches the feed", async ({
  page,
  request,
}) => {
  test.setTimeout(150_000);
  const title = `Not a video ${Date.now()}`;
  const email = await signUp(page, "broken");
  await upload(page, title, {
    name: "notes.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from("this is a text and not a video, whatever the name says. ".repeat(2_000)),
  });

  await expect(page.getByRole("status")).toContainText(
    `Your video "${title}" could not be processed`,
    {
      timeout: 120_000,
    },
  );
  await expect(page.getByText("The file is not a video.")).toBeVisible();
  await expect(page.getByText("Failed")).toBeVisible();
  // a failed video has no page to open from the list
  await expect(page.getByRole("link", { name: new RegExp(title) })).toHaveCount(0);

  await expect(async () => {
    expect(await subjectsTo(request, email)).toEqual([
      `Your video "${title}" could not be processed`,
    ]);
  }).toPass({ timeout: 30_000 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Latest videos" })).toBeVisible();
  await expect(page.getByText(title)).toHaveCount(0);
});

// The refresh cookie is the key of a session. Two tabs that use it at the same moment are one person; a copy used
// later is a thief, and every session of the account ends.
test("two tabs refreshing together stay signed in, and a stolen cookie used later signs everybody out", async ({
  page,
  context,
  request,
}) => {
  test.setTimeout(90_000);
  await signUp(page, "session");
  const stolen = (await context.cookies()).find((cookie) => cookie.name === "refresh_token");
  expect(stolen).toBeDefined();
  const refresh = (cookie: string) =>
    request.post(`${AUTH}/refresh`, { headers: { cookie: `refresh_token=${cookie}` } });

  const [firstTab, secondTab] = await Promise.all([refresh(stolen!.value), refresh(stolen!.value)]);
  expect([firstTab.status(), secondTab.status()]).toEqual([200, 200]);
  const cookies = [firstTab, secondTab].map(
    (response) => /refresh_token=([^;]+)/.exec(response.headers()["set-cookie"] ?? "")?.[1],
  );
  expect(cookies[0]).toBeDefined();
  expect(cookies[0]).not.toEqual(cookies[1]); // each tab got a session of its own
  for (const cookie of cookies) expect((await refresh(cookie!)).status()).toBe(200);

  // after the grace window the same old cookie is a replay: the answer is a refusal and every session ends
  await page.waitForTimeout(11_000);
  expect((await refresh(stolen!.value)).status()).toBe(401);
  expect((await refresh(cookies[0]!)).status()).toBe(401);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});
