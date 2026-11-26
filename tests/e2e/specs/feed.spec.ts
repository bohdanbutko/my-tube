import { expect, test } from "@playwright/test";

import { signUp, upload } from "../support/video";

// A real video goes the whole way: the browser sends it to the storage, the worker makes the renditions and the
// preview, the catalog learns of it from the events, and the feed shows it with a preview fetched with the token.
test("a video that is uploaded shows up in the feed with its preview, and has a page", async ({
  page,
  request,
}) => {
  test.setTimeout(150_000);
  const title = `Test pattern ${Date.now()}`;
  const email = await signUp(page, "feed");
  await upload(page, title); // and goes to "my videos": the video is there at once and turns ready without a reload

  const mine = page.getByRole("link", { name: new RegExp(title) });
  await expect(mine).toBeVisible({ timeout: 100_000 });
  // The page is told when it is ready, without a reload: the notification of the service comes over the open stream.
  await expect(page.getByRole("status")).toContainText(`Your video "${title}" is ready`);

  // The processing takes a few seconds and the events a few more: the feed is asked again until the video is there.
  const card = page.getByRole("link", { name: new RegExp(title) });
  await expect(async () => {
    await page.goto("/");
    await expect(card).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 100_000, intervals: [3_000] });
  await expect(card.getByRole("img", { name: `Preview of ${title}` })).toBeVisible();

  await card.click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();

  // The player loads nothing until play, then every request of the manifests and segments carries the token.
  const player = page.getByLabel(title, { exact: true });
  const segment = page.waitForRequest((request) => /\/files\/.+\.(ts|m4s)$/.test(request.url()));
  await player.evaluate((video: HTMLVideoElement) => {
    video.muted = true; // the browser allows a muted video to start without a gesture
    return video.play();
  });
  expect((await segment).headers()["authorization"]).toMatch(/^Bearer /);
  await expect
    .poll(() => player.evaluate((video: HTMLVideoElement) => video.currentTime))
    .toBeGreaterThan(0);

  // The author is told by email too: the mail server of the stack (Mailpit) keeps it.
  await expect(async () => {
    const mailbox = await request.get(
      `http://localhost:8025/api/v1/search?query=${encodeURIComponent(`to:${email}`)}`,
    );
    const { messages } = await mailbox.json();
    expect(messages.map((message: { Subject: string }) => message.Subject)).toEqual([
      `Your video "${title}" is ready`,
    ]);
  }).toPass({ timeout: 30_000 });

  // The author changes the title on the page of the video: the page and the feed show the new one.
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Title").fill(`${title} (edited)`);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { name: `${title} (edited)` })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("link", { name: new RegExp(`${title} \\(edited\\)`) })).toBeVisible();
});
