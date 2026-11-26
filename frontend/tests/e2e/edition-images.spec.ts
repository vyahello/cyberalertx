import { expect, test, type Page } from "@playwright/test";

/**
 * Each edition shows its own illustration (26 Nov 2026): the UA image of a story
 * carries Ukrainian labels; a UA page never shows an image with English
 * renderer words. The article's image must be the one the API gives this
 * edition (`media.illustrations[lang]`); `null` there means the neutral
 * fallback, never another edition's picture.
 *
 * Needs E2E_API_URL (the API the site reads) to compare with; skipped without it.
 * Not API_URL: api-strict.spec.ts points that at its own mock server while it runs.
 */
const API = process.env.E2E_API_URL ?? "";

async function articleHrefs(page: Page, lang: "en" | "ua", n: number): Promise<string[]> {
  await page.goto(`/${lang}`);
  const hrefs = await page
    .locator(`a[href^="/${lang}/threat/"]`)
    .evaluateAll((as) => as.map((a) => a.getAttribute("href") ?? ""));
  return [...new Set(hrefs.filter((h) => /\/threat\/[0-9a-f]{16}$/.test(h)))].slice(0, n);
}

for (const lang of ["en", "ua"] as const) {
  test(`articles show this edition's illustration (${lang})`, async ({ page, request }) => {
    test.skip(!API, "E2E_API_URL is not set");
    test.setTimeout(120_000); // ten article pages, rendered cold on a fresh server
    let checked = 0;
    for (const href of await articleHrefs(page, lang, 10)) {
      const id = href.split("/").pop()!;
      const post = await (await request.get(`${API}/posts/${id}`)).json();
      const per = post.media?.illustrations;
      const want: string | null = per && lang in per ? per[lang]?.asset_id ?? null : post.media?.illustration?.asset_id ?? null;
      await page.goto(href);
      const img = page.locator("main figure img").first();
      if (want) {
        await expect(img, href).toHaveAttribute("src", new RegExp(`^/media/${want}/`));
        if (lang === "ua") {
          const en = per?.en?.asset_id;
          // a text-bearing image differs per edition; text-free artwork may share one file
          if (en && en !== want) expect(await img.getAttribute("src")).not.toContain(en);
        }
      } else {
        await expect(img, href).toHaveCount(0);
        await expect(page.locator("main [data-testid=visual-fallback]").first(), href).toBeVisible();
      }
      checked++;
    }
    expect(checked).toBeGreaterThan(0);
  });
}
