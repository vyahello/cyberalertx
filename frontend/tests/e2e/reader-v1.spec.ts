import { expect, test, type Page } from "@playwright/test";

/**
 * Reader Experience & Editorial Quality V1 (25 Nov 2026).
 *
 *  - every feed row shows the story's own validated illustration (or, with no
 *    image, a neutral category mark): no text-only row hides an image;
 *  - one event appears once on the front page; the other outlet is named;
 *  - the homepage numbers say what they count ("З" + digit read as "3");
 *  - evidence states: end of support is not an observed attack, an exposed
 *    credential set is not an attack;
 *  - industry and policy news is labelled as such;
 *  - EN and UA editions of one story agree on severity and evidence.
 *
 * Story ids are the 25 Nov edition's; a test whose story is not in the data
 * the server sees skips rather than guesses.
 */

const SONICWALL = "823ccfebdf7ab435";
const CREDENTIALS = "ab7215e59d15b0cd";
const DRUPAL_THN = "f8d0d1935ac4bbfb";
const DRUPAL_BC = "2a09216dda16ef09";

async function home(page: Page, lang: "en" | "ua") {
  await page.goto(`/${lang}`, { waitUntil: "domcontentloaded" });
}

test.describe("feed images", () => {
  for (const lang of ["en", "ua"] as const) {
    test(`${lang}: every feed row has the story's visual, never a hidden image`, async ({ page, request }) => {
      test.setTimeout(120_000);
      await home(page, lang);
      const rows = await page.locator("#feed article[data-treatment]").evaluateAll((els) =>
        els.map((el) => ({
          treatment: el.getAttribute("data-treatment"),
          img: el.querySelector('img[src^="/media/"]')?.getAttribute("src") ?? "",
          fallback: !!el.querySelector('[data-testid="visual-fallback"]'),
        })),
      );
      expect(rows.length).toBeGreaterThan(10);
      rows.forEach((r, i) => expect(r.img || r.fallback, `row ${i} (${r.treatment}) has no visual`).toBeTruthy());
      const srcs = rows.map((r) => r.img).filter(Boolean);
      // Brief (low-priority) rows are part of this: they used to be text-only.
      expect(await page.locator('#feed article[data-treatment="brief"] img[src^="/media/"]').count()).toBeGreaterThan(0);
      // The origin encodes each image on first request (production sits behind a CDN): a few, generous timeout.
      for (const src of srcs.slice(0, 6)) {
        const r = await request.get(src, { timeout: 60_000 });
        expect(r.status(), src).toBe(200);
        expect(r.headers()["content-type"]).toMatch(/^image\//);
      }
    });
  }

  test("brief rows carry a one-line summary when the story has one", async ({ page }) => {
    await home(page, "ua");
    const briefs = page.locator('#feed article[data-treatment="brief"]');
    expect(await briefs.count()).toBeGreaterThan(0);
    expect(await briefs.locator("p.text-ink-muted").count()).toBeGreaterThan(0);
  });
});

test.describe("one event, one place", () => {
  for (const lang of ["en", "ua"] as const) {
    test(`${lang}: the lead and the side rail never show one event twice`, async ({ page }) => {
      await home(page, lang);
      const hero = page.locator('section[aria-labelledby="hero-headline"]');
      const leadHref = await hero.locator("#lead-title a").getAttribute("href");
      const rail = await hero
        .locator('section[aria-labelledby="priority-heading"] a[href*="/threat/"]')
        .evaluateAll((as) => as.map((a) => a.getAttribute("href")));
      const peers = await hero
        .locator('[data-testid="lead-also-reported"] a')
        .evaluateAll((as) => as.map((a) => a.getAttribute("href")));
      expect(new Set(rail).size).toBe(rail.length);
      expect(rail).not.toContain(leadHref);
      for (const p of peers) expect(rail, `peer ${p} is also in the rail`).not.toContain(p);
    });
  }

  test("the two outlets' Drupal briefs (one event) are never both on the front page", async ({ page }) => {
    for (const lang of ["en", "ua"] as const) {
      await home(page, lang);
      const hero = page.locator('section[aria-labelledby="hero-headline"]');
      const hrefs = await hero.locator('#lead-title a, section[aria-labelledby="priority-heading"] a[href*="/threat/"]')
        .evaluateAll((as) => as.map((a) => a.getAttribute("href") ?? ""));
      const both = [DRUPAL_BC, DRUPAL_THN].filter((id) => hrefs.some((h) => h.endsWith(id)));
      expect(both.length, `${lang}: ${both.join(", ")}`).toBeLessThan(2);
    }
  });

  test("the Drupal lead names the other outlet and both briefs stay reachable", async ({ page, request }) => {
    await home(page, "en");
    const also = page.locator('[data-testid="lead-also-reported"]');
    test.skip((await also.count()) === 0, "no same-event pair on the front page in this data");
    await expect(also).toContainText("Also reported by");
    for (const href of await also.locator("a").evaluateAll((as) => as.map((a) => a.getAttribute("href")!))) {
      expect((await request.get(href)).status()).toBe(200);
    }
    // The feed keeps every original article (nothing dropped or merged away).
    expect(await page.locator(`#feed a[href="/en/threat/${DRUPAL_THN}"]`).count()).toBeGreaterThan(0);
  });
});

test.describe("homepage numbers", () => {
  test("UA: the exploitation count is a status and a number, never 'З' next to a digit", async ({ page }) => {
    await home(page, "ua");
    const strip = page.locator('a[href="/ua?exploited=1#feed"]');
    if (await strip.count()) await expect(strip).toHaveText(/^Експлуатацію підтверджено: \d+$/);
    const head = await page.locator('section[aria-labelledby="hero-headline"]').innerText();
    expect(head).not.toMatch(/\d\s*·\s*З\s/);
    expect(head).toMatch(/Опубліковано за 7 днів/i);
    expect(head).toMatch(/\d+ матеріал[а-яіїєґ]* у цьому випуску/);
    expect(head).toMatch(/\d+ джерел[а-яіїєґ]*/);
  });

  test("EN: each number says what it counts", async ({ page }) => {
    await home(page, "en");
    const head = await page.locator('section[aria-labelledby="hero-headline"]').innerText();
    expect(head).toMatch(/Published in the last 7 days/i);
    expect(head).toMatch(/\d+ briefs? in this edition/);
    expect(head).toMatch(/\d+ sources?/);
    const strip = page.locator('a[href="/en?exploited=1#feed"]');
    if (await strip.count()) await expect(strip).toHaveText(/^Exploitation confirmed: \d+$/);
  });

  test("the 'exploitation confirmed' filter and count agree with the badges", async ({ page }) => {
    await home(page, "en");
    const strip = page.locator('a[href="/en?exploited=1#feed"]');
    test.skip((await strip.count()) === 0, "no confirmed exploitation in the last 7 days");
    await page.goto("/en?exploited=1#feed");
    await page.waitForTimeout(800);
    const rows = page.locator("#feed article[data-treatment]");
    const n = await rows.count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) await expect(rows.nth(i)).toContainText("Exploitation confirmed");
  });
});

test.describe("evidence states", () => {
  test("SonicWall Gen 6: end of support, not an observed attack or a compromise", async ({ page }) => {
    for (const lang of ["en", "ua"] as const) {
      const r = await page.goto(`/${lang}/threat/${SONICWALL}`);
      test.skip(r?.status() !== 200 || (await page.getByText(/Brief not found|не знайдено/).count()) > 0,
        "SonicWall story not in this data");
      // The story's own marks: its header and the "At a glance" panel (related stories below have their own).
      const body = (await page.locator("main header").first().innerText()) + "\n" +
        (await page.locator("main aside").first().innerText());
      expect(body).toContain(lang === "en" ? "End of support" : "Підтримку припинено");
      expect(body).not.toContain(lang === "en" ? "Attacks observed" : "Атаки зафіксовано");
      expect(body).not.toContain(lang === "en" ? "Data exposure confirmed" : "Витік даних підтверджено");
    }
  });

  test("an exposed credential set is not reported as an attack", async ({ page }) => {
    const r = await page.goto(`/ua/threat/${CREDENTIALS}`);
    test.skip(r?.status() !== 200, "credentials story not in this data");
    const own = (await page.locator("main header").first().innerText()) + (await page.locator("main aside").first().innerText());
    expect(own).not.toContain("Атаки зафіксовано");
  });

  test("the campaign row does not repeat its own label", async ({ page }) => {
    await page.goto(`/en/threat/347042e7abf2992c`);
    expect(await page.locator("main aside").first().innerText()).not.toMatch(/Campaign:\s*Campaign/);
  });
});

test.describe("industry and policy", () => {
  test("UA: weak-signal industry news is labelled, not presented as a threat", async ({ page }) => {
    await home(page, "ua");
    const k = page.locator('#feed [data-testid="kicker-industry"]');
    test.skip((await k.count()) === 0, "no industry/policy item in this edition");
    await expect(k.first()).toHaveText("Галузь і політика");
  });
});

test.describe("EN/UA equivalence", () => {
  test("the same story carries the same severity and evidence in both editions", async ({ page }) => {
    const read = async (lang: "en" | "ua") => {
      await page.goto(`/${lang}/threat/${DRUPAL_THN}`);
      return (await page.locator("main header").first().innerText()) + "\n" +
        (await page.locator("main aside").first().innerText()) + "\n" + (await page.locator("#sec-sources, section[aria-labelledby=sec-facts]").first().innerText().catch(() => ""));
    };
    const en = await read("en");
    const ua = await read("ua");
    test.skip(!/Drupal/.test(en), "Drupal story not in this data");
    const level = (t: string) => (/Critical|Критичний/.test(t) ? 4 : /High|Високий/.test(t) ? 3 : 0);
    expect(level(en)).toBe(level(ua));
    expect(en).toContain("Critical");
    expect(ua).toContain("Критичний");
    expect(en).toContain("Exploitation confirmed");
    expect(ua).toContain("Експлуатацію підтверджено");
    expect(en.includes("CVE-2026-132165")).toBe(ua.includes("CVE-2026-132165"));
  });
});
