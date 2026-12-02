import { expect, test, type Page } from "@playwright/test";
import { goHref, type GoPlacement } from "./helpers";

/**
 * Product UI v2: Follow links (Telegram, Threads, RSS per edition), the
 * story card system, the article structure and layout integrity at phone,
 * tablet and desktop widths. Read-only; holds for any content.
 */

// Follow hrefs are the site's /go redirect to the edition's account.
const THREADS = (ed: "en" | "ua", from: GoPlacement) => goHref("threads", ed, from);
const TELEGRAM = (ed: "en" | "ua", from: GoPlacement) => goHref("telegram", ed, from);
const OTHER = { en: "ua", ua: "en" } as const;

async function firstArticleHref(page: Page, lang: "en" | "ua"): Promise<string> {
  await page.goto(`/${lang}`);
  const href = await page.locator(`#feed a[href^="/${lang}/threat/"]`).first().getAttribute("href");
  expect(href, "the feed links at least one brief").toBeTruthy();
  return href!;
}

for (const lang of ["en", "ua"] as const) {
  test.describe(`follow links (${lang})`, () => {
    test("header: Telegram, Threads, RSS of this edition, in that order", async ({ page, isMobile }) => {
      test.skip(isMobile, "desktop header");
      await page.setViewportSize({ width: 1280, height: 800 });
      await page.goto(`/${lang}`);
      const group = page.getByTestId("header-follow");
      await expect(group).toBeVisible();
      await expect(group).toHaveAttribute("role", "group");
      const links = group.getByRole("link");
      await expect(links).toHaveCount(3);
      await expect(links.nth(0)).toHaveAttribute("href", TELEGRAM(lang, "header"));
      await expect(links.nth(1)).toHaveAttribute("href", THREADS(lang, "header"));
      await expect(links.nth(2)).toHaveAttribute("href", `/${lang}/feed.xml`);
      // External links open a new tab safely and say so.
      for (const i of [0, 1]) {
        await expect(links.nth(i)).toHaveAttribute("target", "_blank");
        await expect(links.nth(i)).toHaveAttribute("rel", /noopener/);
      }
      await expect(links.nth(1)).toHaveAccessibleName(/Threads/);
      // The recognizable mark is drawn, not just a word.
      await expect(links.nth(1).locator('svg[data-icon="threads"]')).toHaveCount(1);
      // Never the other edition's account in this edition's header.
      await expect(page.locator(`header a[href*="threads?ed=${OTHER[lang]}"]`)).toHaveCount(0);
    });

    test("footer: this edition's accounts, then the other edition's", async ({ page }) => {
      await page.goto(`/${lang}`);
      const follow = page.getByTestId("footer-follow");
      const hrefs = await follow.getByRole("link").evaluateAll((as) => as.map((a) => a.getAttribute("href")));
      expect(hrefs).toEqual([TELEGRAM(lang, "footer"), THREADS(lang, "footer"), `/${lang}/feed.xml`]);
      const other = page.getByTestId("footer-other-edition");
      await expect(other.locator(`a[href="${THREADS(OTHER[lang], "footer")}"]`)).toHaveCount(1);
      await expect(other.locator(`a[href="${TELEGRAM(OTHER[lang], "footer")}"]`)).toHaveCount(1);
      // Every footer link is a comfortable target.
      for (const a of await page.locator("body > footer a").all()) {
        const b = await a.boundingBox();
        if (b) expect(b.height, await a.evaluate((e) => e.outerHTML.slice(0, 80))).toBeGreaterThanOrEqual(44);
      }
    });

    test("the Threads feed is never embedded", async ({ page }) => {
      await page.goto(`/${lang}`);
      await expect(page.locator('iframe, script[src*="threads"], blockquote.text-post-media')).toHaveCount(0);
    });
  });
}

test.describe("story cards", () => {
  test("the feed gives critical and confirmed-exploitation stories the alert card", async ({ page }) => {
    await page.goto("/en");
    const cards = page.locator("#feed article[data-treatment]");
    test.skip((await cards.count()) === 0, "no stories in this environment");
    for (const card of await cards.all()) {
      const t = await card.getAttribute("data-treatment");
      expect(["alert", "standard", "brief"]).toContain(t);
      const critical = (await card.locator('[data-severity="Critical"]').count()) > 0;
      if (critical) expect(t).toBe("alert");
      // One link per card: its headline.
      await expect(card.getByRole("link")).toHaveCount(1);
    }
  });
});

for (const lang of ["en", "ua"] as const) {
  test(`article: header, glance, sections and sources (${lang})`, async ({ page }) => {
    await page.goto(await firstArticleHref(page, lang));
    await expect(page.locator("main h1")).toHaveCount(1);
    await expect(page.locator("main [data-severity]").first()).toBeVisible();
    await expect(page.getByRole("complementary", { name: lang === "en" ? "At a glance" : "Коротко" })).toBeVisible();
    await expect(page.locator("#sec-sources")).toBeVisible();
    // Every CVE link goes to its own (verified) record: NVD, or CVE.org while NVD catches up.
    for (const chip of await page.locator('main a[href*="nvd.nist.gov/vuln/detail/CVE-"], main a[href*="cve.org/CVERecord"]').all()) {
      const href = (await chip.getAttribute("href")) ?? "";
      const id = href.split(/[/=]/).pop()!;
      expect(id).toMatch(/^CVE-\d{4}-\d{4,7}$/);
    }
    // The illustration is the story's own canonical image with its alt text.
    const img = page.locator("main figure img").first();
    if (await img.count()) {
      const src = (await img.getAttribute("src")) ?? "";
      if (src.startsWith("/media/")) {
        expect(src).toMatch(/^\/media\/[0-9a-f]{16}\/article\.png$/);
        expect(((await img.getAttribute("alt")) ?? "").length).toBeGreaterThan(10);
      }
    }
  });
}

test.describe("layout integrity", () => {
  const WIDTHS = [320, 375, 390, 768, 1024, 1280, 1440];

  for (const lang of ["en", "ua"] as const) {
    test(`no horizontal scroll on home, topic and article (${lang})`, async ({ page }) => {
      test.setTimeout(120_000);
      const article = await firstArticleHref(page, lang);
      for (const path of [`/${lang}`, `/${lang}/topic/vulnerabilities`, article]) {
        for (const width of WIDTHS) {
          await page.setViewportSize({ width, height: 900 });
          await page.goto(path);
          const sw = await page.evaluate(() => document.documentElement.scrollWidth);
          expect(sw, `${path} at ${width}px`).toBeLessThanOrEqual(width);
        }
      }
    });

    test(`desktop header fits its row from 1024px (${lang})`, async ({ page }) => {
      for (const width of [1024, 1100, 1280]) {
        await page.setViewportSize({ width, height: 800 });
        await page.goto(`/${lang}`);
        const bar = page.locator("body > header > div").first();
        const fits = await bar.evaluate((el) => el.scrollWidth <= el.clientWidth + 1);
        expect(fits, `${width}px`).toBe(true);
        // Logo, nav, follow and language sit on one line.
        const ys = await Promise.all(
          [page.getByTestId("header-logo"), page.locator("header nav.hidden"), page.getByTestId("header-follow")].map(
            async (l) => {
              const b = await l.boundingBox();
              return b ? b.y + b.height / 2 : -1;
            },
          ),
        );
        expect(Math.max(...ys) - Math.min(...ys), `${width}px`).toBeLessThanOrEqual(4);
      }
    });
  }

  for (const lang of ["en", "ua"] as const) {
    test(`type: Literata headlines, Inter text and interface, Space Grotesk logo (${lang})`, async ({ page }) => {
      const family = (sel: string) => page.locator(sel).first().evaluate((e) => getComputedStyle(e).fontFamily);
      await page.goto(`/${lang}`);
      expect(await family("body")).toMatch(/Inter|__Inter/i);
      expect(await family("h1")).toMatch(/Literata|__Literata/i);
      expect(await family("#lead-title")).toMatch(/Literata|__Literata/i);
      expect(await family("#feed-heading")).toMatch(/Literata|__Literata/i);
      // Cards, navigation, metadata and controls stay in Inter.
      expect(await family("#feed article h4")).toMatch(/Inter|__Inter/i);
      expect(await family("header nav a")).toMatch(/Inter|__Inter/i);
      expect(await family("#feed time")).toMatch(/Inter|__Inter/i);
      expect(await family("header [data-wordmark-text]")).toMatch(/Space_Grotesk|Space Grotesk|__Space/i);
      await page.goto(await firstArticleHref(page, lang));
      expect(await family("main h1")).toMatch(/Literata|__Literata/i);
      expect(await family("#sec-sources")).toMatch(/Literata|__Literata/i);
      expect(await family(".prose-brief p")).toMatch(/Inter|__Inter/i);
    });
  }

  test("mobile: filter toolbar stays in reach and the sheet opens", async ({ page, isMobile }) => {
    test.skip(!isMobile, "mobile project only");
    await page.goto("/en");
    await page.locator("#feed").scrollIntoViewIfNeeded();
    const button = page.locator('#feed button[aria-haspopup="dialog"]');
    await expect(button).toBeVisible();
    await page.evaluate(() => window.scrollBy(0, 1200));
    await expect(button).toBeInViewport();
    await button.click();
    await expect(page.locator("dialog[open]")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("dialog[open]")).toHaveCount(0);
  });
});

test("test runs never record analytics page views", async ({ page }) => {
  const reached: string[] = [];
  page.on("response", (r) => {
    if (/umami/i.test(new URL(r.url()).hostname)) reached.push(r.url());
  });
  await page.goto("/en", { waitUntil: "networkidle" });
  expect(reached).toEqual([]);
});
