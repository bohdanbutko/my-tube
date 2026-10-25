/** The storage answered with a status that is not a success (0 is: it could not be reached). */
export class PartRejected extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`the storage answered ${status}`);
    this.status = status;
  }
}

/**
 * Sends the bytes of a part to the URL the service signed, with a PUT and nothing else (no Authorization: the URL is
 * the credential). XMLHttpRequest, not fetch: only XMLHttpRequest tells how much of the body has gone.
 */
export function putPart(
  url: string,
  body: Blob,
  onProgress: (loaded: number) => void,
  signal?: AbortSignal,
): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException("aborted", "AbortError"));
    const request = new XMLHttpRequest();
    const cancel = () => request.abort();
    // The signal outlives the request: take the listener off when the request is over, or it stays for good.
    const finish = (settle: () => void) => () => {
      signal?.removeEventListener("abort", cancel);
      settle();
    };
    request.open("PUT", url);
    request.upload.onprogress = (event) => onProgress(event.loaded);
    request.onload = finish(() =>
      request.status >= 200 && request.status < 300
        ? resolve()
        : reject(new PartRejected(request.status)),
    );
    request.onerror = finish(() => reject(new PartRejected(0)));
    request.onabort = finish(() => reject(new DOMException("aborted", "AbortError")));
    signal?.addEventListener("abort", cancel, { once: true });
    request.send(body);
  });
}
