import { defineConfig } from "@playwright/test";

/**
 * Browserless tests (`npm run test:unit`): plain Node, no web server, no
 * browser. For modules that need real sockets or pure logic: the sitemap
 * proxy against misbehaving upstreams, the article snapshot derivation.
 * The browser suite is playwright.config.ts (`npm run test:e2e`).
 */
export default defineConfig({
  testDir: "./tests/unit",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  timeout: 30_000,
});
