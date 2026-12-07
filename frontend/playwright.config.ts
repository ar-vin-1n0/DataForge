import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 120000,
  use: {
    baseURL: process.env.STUDIO_URL || "http://localhost:3000",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
    trace: "off",
  },
});
