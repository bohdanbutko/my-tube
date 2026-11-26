/** The addresses of the services; the generated API client is the only place that uses them (0019). */
function required(name: keyof ImportMetaEnv): string {
  const value: unknown = import.meta.env[name];
  if (typeof value !== "string" || value === "") {
    throw new Error(`${name} is not set: copy .env.example to .env`);
  }
  return value;
}

export const config = {
  authUrl: required("VITE_AUTH_URL"),
  videoUploadingUrl: required("VITE_VIDEO_UPLOADING_URL"),
  videoCatalogUrl: required("VITE_VIDEO_CATALOG_URL"),
  videoStreamingUrl: required("VITE_VIDEO_STREAMING_URL"),
  notificationUrl: required("VITE_NOTIFICATION_URL"),
  userUrl: required("VITE_USER_URL"),
};
