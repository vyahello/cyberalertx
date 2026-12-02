import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { GO_DESTINATION, goHref } from "./helpers";

/**
 * Growth Phase 1: real 404s for missing article editions, the edition switch,
 * the sitemap, robots.txt and the /go follow redirect. Read-only: holds for
 * any content. Story ids come from the API's sitemap inventory, so the spec
 * needs E2E_API_URL (the API the site reads); those cases skip without it.
 *
 * Staged runs talk to Next.js directly (no nginx), so the browser's call to
 * the public `/posts/<id>` (made by the 404 page to find the other edition)
 * is forwarded to E2E_API_URL here. In production nginx routes it.
 */
const API = process.env.E2E_API_URL ?? "";

type Entry = { id: string; locales: ("en" | "ua")[] };
let picks: { bilingual?: string; enOnly?: string; uaOnly?: string } | null = null;

async function stories(request: APIRequestContext): Promise<NonNullable<typeof picks>> {
  if (picks) return picks;
  const res = await request.get(`${API}/seo/inventory?limit=2000`);
  expect(res.ok()).toBeTruthy();
  const items = ((await res.json()) as { items: Entry[] }).items;
  const find = (want: string) => items.find((e) => e.locales.join(",") === want)?.id;
  picks = { bilingual: find("en,ua"), enOnly: find("en"), uaOnly: find("ua") };
  return picks;
}

async function proxyPosts(page: Page): Promise<void> {
  if (!API) return;
  await page.route(/\/posts\/[0-9a-f]{16}$/, async (route) => {
    const id = new URL(route.request().url()).pathname.split("/").pop();
    const res = await page.request.get(`${API}/posts/${id}`);
    await route.fulfill({ status: res.status(), body: await res.body(), contentType: "application/json" });
  });
}

function head(html: string): string {
  return html.split("</head>")[0];
}

test.describe("missing article editions are real 404s", () => {
  test.skip(!API, "E2E_API_URL is not set");

  test("UA-only story: 404 in English, 200 in Ukrainian", async ({ request }) => {
    const { uaOnly } = await stories(request);
    test.skip(!uaOnly, "no UA-only story in the inventory");
    const missing = await request.get(`/en/threat/${uaOnly}`);
    expect(missing.status()).toBe(404);
    const h = head(await missing.text());
    expect(h).toMatch(/<meta name="robots" content="noindex/);
    expect(h).not.toMatch(/rel="canonical"/);
    expect(h).not.toMatch(/hrefLang=/i);
    const ok = await request.get(`/ua/threat/${uaOnly}`);
    expect(ok.status()).toBe(200);
    expect(head(await ok.text())).toContain(`<link rel="canonical" href="https://cyberalertx.com/ua/threat/${uaOnly}"`);
  });

  test("EN-only story: 404 in Ukrainian", async ({ request }) => {
    const { enOnly } = await stories(request);
    test.skip(!enOnly, "no EN-only story in the inventory");
    expect((await request.get(`/ua/threat/${enOnly}`)).status()).toBe(404);
    expect((await request.get(`/en/threat/${enOnly}`)).status()).toBe(200);
  });

  test("bilingual story: 200 in both, canonical to itself, hreflang pair", async ({ request }) => {
    const { bilingual } = await stories(request);
    test.skip(!bilingual, "no bilingual story in the inventory");
    for (const lang of ["en", "ua"] as const) {
      const res = await request.get(`/${lang}/threat/${bilingual}`);
      expect(res.status()).toBe(200);
      const h = head(await res.text());
      expect(h).toContain(`<link rel="canonical" href="https://cyberalertx.com/${lang}/threat/${bilingual}"`);
      expect(h).toContain(`hrefLang="en-US" href="https://cyberalertx.com/en/threat/${bilingual}"`);
      expect(h).toContain(`hrefLang="uk" href="https://cyberalertx.com/ua/threat/${bilingual}"`);
      expect(h).not.toMatch(/noindex/);
    }
  });

  test("unknown and malformed ids: 404, noindex, no canonical to the home page", async ({ request }) => {
    for (const path of ["/en/threat/0123456789abcdef", "/ua/threat/0123456789abcdef", "/en/threat/not-an-id"]) {
      const res = await request.get(path);
      expect(res.status(), path).toBe(404);
      const h = head(await res.text());
      expect(h, path).toMatch(/noindex/);
      expect(h, path).not.toMatch(/rel="canonical"/);
    }
  });

  test("the 404 page offers the edition that exists", async ({ page, request }) => {
    const { uaOnly } = await stories(request);
    test.skip(!uaOnly, "no UA-only story in the inventory");
    await proxyPosts(page);
    const res = await page.goto(`/en/threat/${uaOnly}`);
    expect(res?.status()).toBe(404);
    const main = page.locator('main[data-not-found="other-edition"]');
    await expect(main).toBeVisible();
    await expect(main.getByRole("heading", { level: 1 })).toHaveText("This brief isn't available in English.");
    const link = main.getByRole("link", { name: "Read it in Ukrainian" });
    await expect(link).toHaveAttribute("href", `/ua/threat/${uaOnly}`);
    await expect(main.getByRole("link", { name: "Back to the briefing" })).toHaveAttribute("href", "/en");
    await expect(page).toHaveTitle(/isn't available in English/);
    // Header and footer still render around it.
    await expect(page.locator("header").first()).toBeVisible();
    await expect(page.locator("body > footer")).toBeVisible();
  });

  test("an unknown id gets a localized not-found page", async ({ page }) => {
    await proxyPosts(page);
    const res = await page.goto("/ua/threat/0123456789abcdef");
    expect(res?.status()).toBe(404);
    const main = page.locator('main[data-not-found="missing"]');
    await expect(main.getByRole("heading", { level: 1 })).toHaveText("Матеріал не знайдено");
    await expect(main.getByRole("link", { name: "До огляду кіберзагроз" })).toHaveAttribute("href", "/ua");
  });
});

test.describe("edition switch on articles", () => {
  test.skip(!API, "E2E_API_URL is not set");

  test("a missing translation is shown but not linked", async ({ request }) => {
    const { uaOnly, bilingual } = await stories(request);
    test.skip(!uaOnly || !bilingual, "inventory lacks a UA-only or bilingual story");
    const ua = await (await request.get(`/ua/threat/${uaOnly}`)).text();
    // Server-rendered: crawlers never see a link to the missing EN page.
    expect(ua).toContain('data-unavailable="en"');
    expect(ua).not.toContain(`href="/en/threat/${uaOnly}"`);
    const bi = await (await request.get(`/en/threat/${bilingual}`)).text();
    expect(bi).not.toContain("data-unavailable");
    expect(bi).toContain(`href="/ua/threat/${bilingual}"`);
  });

  test("the switch in the browser", async ({ page, request, isMobile }) => {
    const { uaOnly } = await stories(request);
    test.skip(!uaOnly, "no UA-only story in the inventory");
    await page.goto(`/ua/threat/${uaOnly}`);
    const group = page.getByRole("group", { name: "Мова" });
    await expect(group.locator('[data-unavailable="en"]')).toBeVisible();
    await expect(group.getByRole("link")).toHaveCount(1);
    await expect(group.locator('[data-unavailable="en"]')).toHaveAttribute("title", "Недоступно англійською");
    if (!isMobile) {
      await page.goto("/ua");
      await expect(page.getByRole("group", { name: "Мова" }).getByRole("link")).toHaveCount(2);
    }
  });
});

test.describe("sitemap and robots", () => {
  test("sitemap.xml lists homes, topics and article editions", async ({ request }) => {
    const res = await request.get("/sitemap.xml");
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain("application/xml");
    const xml = await res.text();
    expect(xml.startsWith("<?xml")).toBeTruthy();
    for (const p of ["/en", "/ua", "/en/topic/vulnerabilities", "/ua/topic/phishing"]) {
      expect(xml).toContain(`<loc>https://cyberalertx.com${p}</loc>`);
    }
    const locs = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
    expect(new Set(locs).size).toBe(locs.length);
    expect(locs.filter((l) => l.includes("/threat/")).length).toBeGreaterThan(200);
    if (API) {
      const { uaOnly, enOnly, bilingual } = await stories(request);
      if (uaOnly) {
        expect(xml).toContain(`/ua/threat/${uaOnly}<`);
        expect(xml).not.toContain(`/en/threat/${uaOnly}<`);
      }
      if (enOnly) expect(xml).not.toContain(`/ua/threat/${enOnly}<`);
      if (bilingual) {
        expect(xml).toContain(`/en/threat/${bilingual}<`);
        expect(xml).toContain(`/ua/threat/${bilingual}<`);
      }
    }
  });

  test("robots.txt points at the sitemap and keeps crawlers off /go", async ({ request }) => {
    const txt = await (await request.get("/robots.txt")).text();
    expect(txt).toContain("Sitemap: https://cyberalertx.com/sitemap.xml");
    expect(txt).toContain("Disallow: /go/");
  });
});

test.describe("/go follow redirect", () => {
  for (const platform of ["telegram", "threads"] as const) {
    for (const ed of ["en", "ua"] as const) {
      test(`${platform} ${ed}: 302 to the configured account, no-store`, async ({ request }) => {
        const res = await request.get(goHref(platform, ed, "footer"), { maxRedirects: 0 });
        expect(res.status()).toBe(302);
        expect(res.headers()["location"]).toBe(GO_DESTINATION[platform][ed]);
        expect(res.headers()["cache-control"]).toBe("no-store");
      });
    }
  }

  test("never an open redirect", async ({ request }) => {
    const evil = "https://evil.example/";
    for (const path of [
      `/go/telegram?ed=en&from=footer&to=${encodeURIComponent(evil)}&url=${encodeURIComponent(evil)}`,
      `/go/telegram?ed=${encodeURIComponent(evil)}&from=${encodeURIComponent(evil)}`,
      `/go/threads?ed=ua&from=article&story=${encodeURIComponent(evil)}`,
    ]) {
      const res = await request.get(path, { maxRedirects: 0 });
      expect(res.status(), path).toBe(302);
      expect(res.headers()["location"], path).toMatch(/^https:\/\/(t\.me\/cyberalertx_|www\.threads\.com\/@cyberalertx)/);
    }
    for (const path of ["/go/evil", `/go/${encodeURIComponent(evil)}`, "/go/rss?ed=en"]) {
      expect((await request.get(path, { maxRedirects: 0 })).status(), path).toBe(404);
    }
  });

  test("HEAD answers the redirect too", async ({ request }) => {
    const res = await request.head(goHref("threads", "ua", "header"), { maxRedirects: 0 });
    expect(res.status()).toBe(302);
    expect(res.headers()["location"]).toBe(GO_DESTINATION.threads.ua);
  });
});
