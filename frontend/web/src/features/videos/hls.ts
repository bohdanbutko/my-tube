// oxlint-disable-next-line import/no-named-as-default -- the default export is the documented way to use hls.js
import Hls, { ErrorTypes, Events } from "hls.js";

import { config } from "@/config";
import { refreshSession } from "@/features/auth/session";
import { useSession } from "@/features/auth/session-store";

export function manifestUrl(bucket: string, key: string): string {
  return `${config.videoStreamingUrl}/files/${bucket}/${key}`;
}

/** hls.js asks the browser for the manifests and the segments itself, so the token goes in through this hook (0039). */
export function authorizeRequest(xhr: XMLHttpRequest): void {
  const token = useSession.getState().accessToken;
  if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
}

/**
 * A player that loads nothing until `startLoad` (the user presses play). A 401 means the token has expired: it is
 * renewed and the loading goes on; `onFatal` hears of anything that cannot be mended.
 */
export function createHls(onFatal: () => void): Hls {
  const hls = new Hls({ autoStartLoad: false, xhrSetup: authorizeRequest });
  hls.on(Events.ERROR, (_event, data) => {
    if (!data.fatal) return;
    const unauthorized = data.type === ErrorTypes.NETWORK_ERROR && data.response?.code === 401;
    if (!unauthorized) return onFatal();
    void refreshSession().then((renewed) => (renewed ? hls.startLoad() : onFatal()));
  });
  return hls;
}

// oxlint-disable-next-line import/no-named-as-default-member -- `isSupported` is a static of the class only
export const hlsSupported = () => Hls.isSupported();
