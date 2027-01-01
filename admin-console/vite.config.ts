import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // VERCEL_ENV is set by Vercel's builds and turns visitor counting on (see main.tsx).
  envPrefix: ["VITE_", "VERCEL_ENV"],
  server: {
    port: 5174,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    testTimeout: 20_000,
    // Playwright specs live in e2e/ and run under `npm run test:e2e`; e2e-record/ is the video recording (`npm run record:walkthrough`).
    exclude: ["e2e/**", "e2e-record/**", "node_modules/**", "dist/**"],
  },
});
