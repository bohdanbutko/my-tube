import { defineConfig } from "@playwright/test";

const web = "http://localhost:5173"; // the origin that auth allows in AUTH_CORS_ORIGINS

export default defineConfig({
  testDir: "specs",
  // The resilience scenarios stop containers of the stack: they run alone (`mise run resilience`), never with the others.
  projects: [
    { name: "e2e", testIgnore: /resilience/ },
    { name: "resilience", testMatch: /resilience\.spec\.ts/ },
  ],
  use: { baseURL: web, trace: "retain-on-failure" },
  webServer: {
    command: "mise run dev",
    cwd: "../../frontend/web",
    url: web,
    reuseExistingServer: true, // a dev server that is already running is used as it is
    // The addresses of the services in the stack (docker-compose publishes them on 8000 and 8002); the environment wins
    // over .env.
    env: {
      VITE_AUTH_URL: "http://localhost:8000",
      VITE_VIDEO_UPLOADING_URL: "http://localhost:8002",
      VITE_VIDEO_CATALOG_URL: "http://localhost:8004",
      VITE_VIDEO_STREAMING_URL: "http://localhost:8006",
      VITE_NOTIFICATION_URL: "http://localhost:8005",
      VITE_USER_URL: "http://localhost:8001",
    },
  },
});
