import { test, expect } from "@playwright/test";

/**
 * A related story opens at its top (8 Dec 2026). The header's language switch
 * is a parallel route (`@switcher`), so article → article changes two
 * segments and Next.js handed its scroll-to-top to the switcher, which is
 * always on screen in the sticky header: the reader landed at the bottom of
 * the next story. `SwitcherSlot` makes Next skip it. Mobile is where the
 * related list sits far below the fold, but the rule holds on every width.
 */
for (const locale of ["en", "ua"] as const) {
  test(`a related story opens at its top (${locale}) @e2e`, async ({ page }) => {
    await page.goto(`/${locale}`, { waitUntil: "networkidle" });
    const first = page.locator(`#feed article a[href^="/${locale}/threat/"]`).first();
    test.skip((await first.count()) === 0, "feed has no articles in this environment");
    // Open the story directly: the test is about the second navigation.
    await page.goto((await first.getAttribute("href"))!, { waitUntil: "networkidle" });

    const related = page.locator(`main a[href^="/${locale}/threat/"]`).last();
    test.skip((await related.count()) === 0, "article has no related stories here");
    await related.scrollIntoViewIfNeeded();
    expect(await page.evaluate(() => window.scrollY), "the related list is below the fold").toBeGreaterThan(300);

    const href = await related.getAttribute("href");
    // A click during hydration can be dropped (O50): retry the tap, not the check.
    await expect(async () => {
      await related.click();
      await expect(page).toHaveURL(new RegExp(`${href}$`), { timeout: 3_000 });
    }).toPass({ timeout: 20_000 });
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(50);
    await expect(page.getByRole("heading", { level: 1 })).toBeInViewport();
  });
}
