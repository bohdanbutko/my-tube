import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { compose, replayFromTheStart } from "../support/stack";
import { signUp, upload } from "../support/video";

// E11-S4. Each scenario breaks something in the running stack, uploads a video, and puts it right: after the recovery the
// video has reached its final state, and the author has been told once. They change the stack (they stop containers), so
// they are a project of their own: `mise run resilience`, not part of `mise run e2e`.
test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const MAILPIT = "http://localhost:8025";

async function emailsTo(request: APIRequestContext, address: string): Promise<string[]> {
  const search = await request.get(`${MAILPIT}/api/v1/search`, {
    params: { query: `to:${address}` },
  });
  const { messages } = (await search.json()) as { messages: { Subject: string }[] };
  return messages.map((message) => message.Subject);
}

async function totalEmails(request: APIRequestContext): Promise<number> {
  return ((await (await request.get(`${MAILPIT}/api/v1/messages`)).json()) as { total: number })
    .total;
}

async function readyCards(page: Page, title: string): Promise<number> {
  await page.goto("/my-videos");
  await expect(page.getByRole("heading", { name: "My videos" })).toBeVisible();
  return page.getByRole("link", { name: new RegExp(title) }).count();
}

test("the transcoding worker is down: the job waits in the queue, and the video is ready when the worker is back", async ({
  page,
  request,
}) => {
  const title = `Worker down ${Date.now()}`;
  const email = await signUp(page, "worker");
  compose("stop", "video-processing-worker");
  try {
    await upload(page, title);
    await page.waitForTimeout(8_000); // time enough for the job to be queued and to be taken, if anybody could
    await expect(page.getByText("Processing")).toBeVisible();
    expect(await emailsTo(request, email)).toEqual([]);
  } finally {
    compose("start", "video-processing-worker");
  }

  await expect(page.getByRole("status")).toContainText(`Your video "${title}" is ready`, {
    timeout: 120_000,
  });
  await expect
    .poll(() => emailsTo(request, email), { timeout: 30_000 })
    .toEqual([`Your video "${title}" is ready`]);
  await page.waitForTimeout(5_000); // a second email, if there were a bug that sends one
  expect(await emailsTo(request, email)).toHaveLength(1);
  expect(await readyCards(page, title)).toBe(1);
});

test("Kafka is down: the upload is accepted, the events wait in the outbox, and everything arrives when Kafka is back", async ({
  page,
  request,
}) => {
  const title = `Kafka down ${Date.now()}`;
  const email = await signUp(page, "kafka");
  compose("stop", "kafka");
  try {
    await upload(page, title); // the upload does not need the broker: the event is saved with the upload
    // The catalog learns of the video from the event, so until Kafka is back the list is empty (the eventual consistency
    // of the design, idea I-31): the backlog of the outbox is where the video waits.
    // the backlog of the outbox is what the dashboard shows
    await expect
      .poll(
        async () => {
          const response = await request.get("http://localhost:9090/api/v1/query", {
            params: { query: "sum(mytube_outbox_unpublished)" },
          });
          const body = (await response.json()) as {
            data: { result: { value: [number, string] }[] };
          };
          return Number(body.data.result[0]?.value[1] ?? 0);
        },
        { timeout: 60_000, intervals: [3_000] },
      )
      .toBeGreaterThanOrEqual(1);
  } finally {
    compose("start", "kafka");
  }

  await expect(page.getByRole("status")).toContainText(`Your video "${title}" is ready`, {
    timeout: 180_000,
  });
  await expect
    .poll(() => emailsTo(request, email), { timeout: 30_000 })
    .toEqual([`Your video "${title}" is ready`]);
  expect(await readyCards(page, title)).toBe(1);
});

test("the events are delivered again: nobody is emailed twice and no video is made twice", async ({
  page,
  request,
}) => {
  const title = `Redelivery ${Date.now()}`;
  const email = await signUp(page, "redelivery");
  await upload(page, title);
  await expect(page.getByRole("status")).toContainText(`Your video "${title}" is ready`, {
    timeout: 120_000,
  });
  await expect.poll(() => emailsTo(request, email), { timeout: 30_000 }).toHaveLength(1);
  const before = await totalEmails(request);

  // Both consumers read every topic again from its first event, as after a restore of the broker.
  compose("stop", "notification-consumer", "video-catalog-consumer");
  try {
    replayFromTheStart("notification");
    replayFromTheStart("video-catalog");
  } finally {
    compose("start", "notification-consumer", "video-catalog-consumer");
  }
  await expect
    .poll(
      async () => {
        const response = await request.get("http://localhost:9090/api/v1/query", {
          params: {
            // A partition that never had an event has no committed offset and the exporter reports -1 for it.
            query:
              'sum(clamp_min(kafka_consumergroup_lag{consumergroup=~"notification|video-catalog"}, 0))',
          },
        });
        const body = (await response.json()) as { data: { result: { value: [number, string] }[] } };
        return Number(body.data.result[0]?.value[1] ?? -1);
      },
      { timeout: 120_000, intervals: [5_000] },
    )
    .toBe(0); // everything is read again
  await page.waitForTimeout(5_000);

  expect(await totalEmails(request)).toBe(before);
  expect(await emailsTo(request, email)).toHaveLength(1);
  expect(await readyCards(page, title)).toBe(1);
});
