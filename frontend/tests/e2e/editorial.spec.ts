import { expect, test, type Page } from "@playwright/test";

/**
 * Editorial-quality upgrade: public-facing guarantees that hold for any
 * content (no fixture articles required).
 */

const AI_AUTHORSHIP = /AI editorial|editorial pipeline|written by .{0,20}\bAI\b|на основі ШІ|редакційна система/i;

/**
 * The page's own words: everything the publication writes about itself
 * (site header and footer, the article's meta line, attribution), without the
 * story's text. A story may itself be about AI ("інструменти атаки на основі
 * ШІ", 26 Nov): that is reporting, not a claim of AI authorship, and checking
 * the whole body made this test depend on which story was first on the
 * homepage (O51).
 */
async function publicationText(page: Page): Promise<string> {
  return page.evaluate(() => {
    const root = document.body.cloneNode(true) as HTMLElement;
    const story = [
      "script, style, noscript, template", // not shown: JSON-LD and the page's data carry the story text too
      "main article h1", // the story's headline
      "main article header p", // its standfirst
      "main article section:not(:has(#sec-sources))", // what happened, why, what to do, facts, ...
      "main article figure", // the illustration and its credit
      "main article aside", // at-a-glance facts from the story
      "section:has(#sec-sources) li", // other outlets' headlines
      "li:has(a[href*='/threat/'])", // story rows (homepage, topic lists, related)
      "article:has(a[href*='/threat/'])", // story cards
      "a[href*='/threat/']", // any other story link text
    ];
    for (const sel of story) root.querySelectorAll(sel).forEach((el) => el.remove());
    return root.textContent ?? "";
  });
}

async function firstArticleHref(page: Page, lang: "en" | "ua"): Promise<string> {
  await page.goto(`/${lang}`);
  const href = await page.locator(`a[href^="/${lang}/threat/"]`).first().getAttribute("href");
  expect(href, "the homepage links at least one brief").toBeTruthy();
  return href!;
}

for (const lang of ["en", "ua"] as const) {
  test.describe(`editorial (${lang})`, () => {
    test("homepage says what the publication is", async ({ page }) => {
      await page.goto(`/${lang}`);
      await expect(page.locator("h1").first()).toHaveText(
        lang === "en" ? "Cyber threat briefing" : "Огляд кіберзагроз",
      );
      const own = await publicationText(page);
      expect(own, "the homepage's own text is checked, not empty").toContain(
        lang === "en" ? "Cyber threat briefing" : "Огляд кіберзагроз",
      );
      expect(own).not.toMatch(AI_AUTHORSHIP);
    });

    test("article: no AI authorship, no generic background, clear attribution", async ({ page }) => {
      await page.goto(await firstArticleHref(page, lang));
      await expect(page.locator("#sec-sources")).toBeVisible(); // the article has rendered
      const own = await publicationText(page);
      expect(own, "the attribution line is part of the checked text").toContain(lang === "en" ? "Source:" : "Джерело:");
      expect(own).not.toMatch(AI_AUTHORSHIP);
      await expect(page.getByRole("heading", { name: /Background: this kind of attack|Контекст: такі атаки загалом/ }))
        .toHaveCount(0);
      await expect(page.locator("#sec-sources")).toBeVisible();
      await expect(page.locator("section:has(#sec-sources)")).toContainText(lang === "en" ? "Source:" : "Джерело:");
    });

    test("article: problem reports are separate from attribution and the vote", async ({ page }) => {
      await page.goto(await firstArticleHref(page, lang));
      const group = page.getByRole("group", {
        name: lang === "en" ? "Report a problem with this brief" : "Повідомити про проблему в матеріалі",
      });
      await expect(group.getByRole("button")).toHaveCount(3);
      await expect(page.locator("section:has(#sec-sources)").getByRole("button")).toHaveCount(0);
    });

    test("article: the 'What to do' anchor points at the actions", async ({ page }) => {
      await page.goto(await firstArticleHref(page, lang));
      const anchor = page.locator('a[href="#actions"]');
      if ((await anchor.count()) > 0) {
        await expect(page.locator("#actions")).toHaveCount(1);
      }
    });
  });
}
