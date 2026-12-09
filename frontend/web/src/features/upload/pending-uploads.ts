import { z } from "zod";
import { create } from "zustand";

import { useSession } from "@/features/auth/session-store";
import { userIdOf } from "@/features/auth/user-id";
import { queryClient } from "@/lib/query-client";

import { discardUpload, uploadVideo, type UploadResult } from "./upload";

export interface Pending {
  id: string;
  ownerId: string;
  title: string;
  description: string;
  fileName: string;
  /** `sent`: the file is in the storage and the video is not in the list of the service yet. */
  status: "uploading" | "interrupted" | "sent" | "refused";
  uploaded: number;
  total: number;
  startedAt: number;
  videoId?: string;
  message?: string;
}

const STORAGE_KEY = "pending-uploads";
export const KEEP_FOR_MS = 24 * 60 * 60 * 1000;

/** What cannot be kept in the browser storage: the file and the way to stop its upload. */
const runs = new Map<string, { file: File; controller: AbortController }>();

const kept = z.object({
  id: z.string(),
  ownerId: z.string(),
  title: z.string(),
  description: z.string(),
  fileName: z.string(),
  status: z.enum(["uploading", "interrupted", "sent", "refused"]),
  uploaded: z.number(),
  total: z.number(),
  startedAt: z.number(),
  videoId: z.string().optional(),
  message: z.string().optional(),
});

/** What the browser kept, tile by tile: a tile that is not what this code wrote is dropped, the others stay. */
export function loadPending(): Pending[] {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
    if (!Array.isArray(stored)) return [];
    // A reload cut the upload that was on its way: the file is gone from memory, the user chooses it again.
    return stored.flatMap((candidate: unknown) => {
      const parsed = kept.safeParse(candidate);
      if (!parsed.success) return [];
      const item = parsed.data;
      return [item.status === "uploading" ? { ...item, status: "interrupted" as const } : item];
    });
  } catch {
    return [];
  }
}

function save(items: Pending[]) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch {
    // the browser refuses storage (private mode, full): the tiles live until the reload
  }
}

interface PendingState {
  items: Pending[];
  /** Drops what the service lists now and what is a day old. */
  reconcile: (listedIds: ReadonlySet<string>, now?: number) => void;
  remove: (id: string) => void;
  /** Stops what is on its way and forgets every tile (the log-out). */
  clear: () => void;
}

export const usePending = create<PendingState>()(() => ({
  items: loadPending(),
  reconcile: (listedIds, now = Date.now()) => {
    const expired = usePending
      .getState()
      .items.filter((tile) => now - tile.startedAt >= KEEP_FOR_MS);
    // An upload that was not sent has no other way to end: the service would keep it as open for the rest of its day.
    for (const tile of expired) {
      if (tile.videoId && isUnsent(tile)) void discardUpload(tile.videoId, runs.get(tile.id)?.file);
    }
    update((items) =>
      items.filter(
        (item) =>
          now - item.startedAt < KEEP_FOR_MS && !(item.videoId && listedIds.has(item.videoId)),
      ),
    );
  },
  remove: (id) => {
    const tile = usePending.getState().items.find((candidate) => candidate.id === id);
    if (tile?.videoId && isUnsent(tile)) void discardUpload(tile.videoId, runs.get(id)?.file);
    runs.delete(id);
    update((items) => items.filter((item) => item.id !== id));
  },
  clear: () => {
    for (const { controller } of runs.values()) controller.abort();
    runs.clear();
    update(() => []);
  },
}));

/** An upload that was started and is not in the service's hands yet: it counts against the quota until it ends. */
const isUnsent = (item: Pending) => item.status === "uploading" || item.status === "interrupted";

const GIVE_UP_WAIT_MS = 3000;

/** For the log-out: asks the service to drop the unsent uploads (it waits a little, never for long). */
export async function discardUnsent(): Promise<void> {
  const unsent = usePending
    .getState()
    .items.flatMap((item) =>
      item.videoId && isUnsent(item) ? [discardUpload(item.videoId, runs.get(item.id)?.file)] : [],
    );
  await Promise.race([
    Promise.allSettled(unsent),
    new Promise<void>((resolve) => setTimeout(resolve, GIVE_UP_WAIT_MS)),
  ]);
}

function update(change: (items: Pending[]) => Pending[]) {
  usePending.setState((state) => {
    const items = change(state.items);
    if (items.length === state.items.length && items.every((item, i) => item === state.items[i])) {
      return state;
    }
    save(items);
    return { items };
  });
}

function patch(id: string, changes: Partial<Pending>) {
  update((items) => items.map((item) => (item.id === id ? { ...item, ...changes } : item)));
}

function finish(id: string, result: UploadResult) {
  if (result.ok) {
    patch(id, { status: "sent", videoId: result.videoId });
    // The list may have settled with every video ready, and then nothing asks it again.
    void queryClient.invalidateQueries({ queryKey: ["my-videos"] });
  } else if (result.reason === "cancelled") {
    usePending.getState().remove(id);
  } else if (result.reason === "too-many") {
    patch(id, {
      status: "refused",
      message: "Too many uploads: cancel or finish some, or wait until tomorrow.",
    });
  } else if (result.reason === "interrupted") {
    patch(id, { status: "interrupted" });
  } else {
    const message = Object.values(result.fields).join(" ") || "The service refused the video.";
    patch(id, { status: "refused", message });
  }
}

async function run(id: string) {
  const current = runs.get(id);
  if (!current) return;
  patch(id, { status: "uploading", uploaded: 0 });
  const item = usePending.getState().items.find((candidate) => candidate.id === id);
  if (!item) return;
  const result = await uploadVideo({
    file: current.file,
    title: item.title,
    description: item.description,
    signal: current.controller.signal,
    onStarted: (videoId) => patch(id, { videoId }),
    onProgress: (uploaded, total) => patch(id, { uploaded, total }),
  });
  finish(id, result);
}

/** Starts the upload of a video in the background: it goes on when the user leaves the page. */
export function startUpload(file: File, title: string, description: string) {
  const ownerId = userIdOf(useSession.getState().accessToken);
  if (!ownerId) return;
  const id = crypto.randomUUID();
  runs.set(id, { file, controller: new AbortController() });
  const item: Pending = {
    id,
    ownerId,
    title,
    description,
    fileName: file.name,
    status: "uploading",
    uploaded: 0,
    total: file.size,
    startedAt: Date.now(),
  };
  update((items) => [...items, item]);
  void run(id);
}

/** Tries again an upload that was interrupted; what the storage already has is not sent again. */
export function retryUpload(id: string) {
  const current = runs.get(id);
  if (!current) return;
  runs.set(id, { ...current, controller: new AbortController() });
  void run(id);
}

export function cancelUpload(id: string) {
  runs.get(id)?.controller.abort();
}

/** Can this tile go on by itself (the file is still in memory), or must the user choose the file again? */
export const canRetry = (id: string) => runs.has(id);
