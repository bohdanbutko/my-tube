/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_AUTH_URL: string;
  readonly VITE_VIDEO_UPLOADING_URL: string;
  readonly VITE_VIDEO_CATALOG_URL: string;
  readonly VITE_VIDEO_STREAMING_URL: string;
  readonly VITE_NOTIFICATION_URL: string;
  readonly VITE_USER_URL: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
