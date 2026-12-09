/**
 * Which upload belongs to which file, in the browser, so that an upload goes on after a reload or a drop of the net.
 * A file is told apart by its name, size, and time of change; the browser lets a page see no more of it.
 */
const PREFIX = "upload:";
const key = (file: File) => `${PREFIX}${file.name}:${file.size}:${file.lastModified}`;

export function findUpload(file: File): string | null {
  try {
    return localStorage.getItem(key(file));
  } catch {
    return null; // storage can be blocked: the upload then simply cannot be continued after a reload
  }
}

export function rememberUpload(file: File, videoId: string): void {
  try {
    localStorage.setItem(key(file), videoId);
  } catch {
    // see above
  }
}

/** Every record, for the log-out. */
export function forgetUploads(): void {
  try {
    for (const name of Object.keys(localStorage)) {
      if (name.startsWith(PREFIX)) localStorage.removeItem(name);
    }
  } catch {
    // see above
  }
}

export function forgetUpload(file: File): void {
  try {
    localStorage.removeItem(key(file));
  } catch {
    // see above
  }
}
