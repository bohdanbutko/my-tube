import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { port: 5173, strictPort: true }, // the origin that auth allows in AUTH_CORS_ORIGINS
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/setup.ts"],
    env: {
      VITE_AUTH_URL: "http://auth.test",
      VITE_VIDEO_UPLOADING_URL: "http://uploading.test",
      VITE_VIDEO_CATALOG_URL: "http://catalog.test",
      VITE_VIDEO_STREAMING_URL: "http://streaming.test",
      VITE_NOTIFICATION_URL: "http://notification.test",
      VITE_USER_URL: "http://user.test",
    },
  },
});
