import { expect, test } from "@playwright/test";

import { signUp, upload } from "../support/video";

const TEMPO = "http://localhost:3200";

// The services every video goes through, from the request of the upload to the email: one trace has a span of each.
const PATH_OF_A_VIDEO = [
  "video-uploading",
  "video-uploading-outbox-publisher",
  "video-processing-consumer",
  "video-processing-worker",
  "video-processing-outbox-publisher",
  "video-catalog-consumer",
  "notification-consumer",
];

async function servicesOfTrace(
  request: import("@playwright/test").APIRequestContext,
  traceId: string,
): Promise<string[]> {
  const response = await request.get(`${TEMPO}/api/traces/${traceId}`);
  if (!response.ok()) return [];
  const { batches } = (await response.json()) as {
    batches: { resource: { attributes: { key: string; value: { stringValue?: string } }[] } }[];
  };
  const names = batches.flatMap((batch) =>
    batch.resource.attributes
      .filter((attribute) => attribute.key === "service.name")
      .map((attribute) => attribute.value.stringValue ?? ""),
  );
  return [...new Set(names)];
}

// E11-S1: a video's path from the upload to the notification is a single trace.
test("an uploaded video has one trace from the upload to the email", async ({ page, request }) => {
  test.setTimeout(180_000);
  const started = Math.floor(Date.now() / 1000);
  const title = `Trace ${Date.now()}`;
  await signUp(page, "trace");
  await upload(page, title);
  await expect(page.getByRole("status")).toContainText(`Your video "${title}" is ready`, {
    timeout: 100_000,
  });

  // The spans are sent in batches and Tempo takes a few seconds to index them: look until a trace has them all.
  await expect(async () => {
    const search = await request.get(`${TEMPO}/api/search`, {
      params: {
        q: '{ resource.service.name = "notification-consumer" }',
        start: String(started),
        end: String(Math.floor(Date.now() / 1000) + 5),
        limit: "20",
      },
    });
    const { traces = [] } = (await search.json()) as { traces?: { traceID: string }[] };
    const found: string[][] = [];
    for (const { traceID } of traces) found.push(await servicesOfTrace(request, traceID));
    expect(found.some((services) => PATH_OF_A_VIDEO.every((name) => services.includes(name)))).toBe(
      true,
    );
  }).toPass({ timeout: 60_000, intervals: [3_000] });
});
