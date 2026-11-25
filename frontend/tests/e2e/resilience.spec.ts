import { expect, test, type APIRequestContext } from "@playwright/test";

/**
 * API failure handling on a real production build (`next start`) behind the
 * fault-injection proxy (tests/support/fault-proxy.mjs), which sits between
 * the Next.js server's API_URL and the API:
 *
 *   FAULT_URL=http://127.0.0.1:<proxy> BASE_URL=http://127.0.0.1:<next> \
 *     npx playwright test tests/e2e/resilience.spec.ts --project=chromium --workers=1
 *
 * Skipped unless FAULT_URL is set: it arms faults on the server it talks to,
 * so it must never run against production or alongside other specs.
 *
 * What it proves, with real ISR:
 *   - a genuinely empty API answer renders and caches the empty state;
 *   - a timeout or network failure during background revalidation keeps the
 *     last good page (stories still shown), and the next request after the
 *     API recovers regenerates it;
 *   - a page never rendered answers an error (500) for a server error or a
 *     timeout, is not cached as "not found", and renders normally on the
 *     next request once the API recovers;
 *   - a genuine 404 still renders "Brief not found".
 */

const FAULT = process.env.FAULT_URL ?? "";
test.describe.configure({ mode: "serial" });
test.skip(!FAULT, "set FAULT_URL to run the fault-injection checks");
test.beforeEach(({}, info) => {
  test.skip(info.project.name !== "chromium", "runs once, in one project");
});

async function arm(req: APIRequestContext, mode: string, match = ".") {
  const r = await req.get(`${FAULT}/__fault?mode=${mode}&match=${encodeURIComponent(match)}`);
  expect(r.ok()).toBe(true);
}

const storyIds = (html: string, lang: string) =>
  [...new Set(html.match(new RegExp(`href="/${lang}/threat/[0-9a-f]{16}"`, "g")) ?? [])].sort();
const storyLinks = (html: string, lang: string) => storyIds(html, lang).length;

/** How many requests the proxy has failed or passed so far. */
async function hits(req: APIRequestContext): Promise<Record<string, number>> {
  return ((await (await req.get(`${FAULT}/__fault`)).json()) as { hits: Record<string, number> }).hits;
}

/**
 * Request `path` (every 5 s) until the proxy has handled at least one more
 * API call of `kind` than before, i.e. a revalidation really reached the API
 * with the armed fault (or, for "pass", really reached the healthy API).
 * Page and data caches each have their own window, so "the page is stale"
 * alone does not prove the API was called. `check` sees every response.
 */
async function untilApiHit(
  req: APIRequestContext,
  path: string,
  kind: string,
  maxMs: number,
  check?: (status: number, html: string) => void,
) {
  const start = (await hits(req))[kind] ?? 0;
  const t0 = Date.now();
  for (;;) {
    const r = await req.get(path);
    check?.(r.status(), await r.text());
    if (((await hits(req))[kind] ?? 0) > start) return;
    expect(Date.now() - t0, `${path}: no ${kind} API call within ${maxMs} ms`).toBeLessThan(maxMs);
    await new Promise((res) => setTimeout(res, 5000));
  }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

test.afterEach(async ({ request }) => {
  await arm(request, "pass");
});

test("homepage: a genuine empty answer renders the empty state; recovery restores stories", async ({ request }) => {
  test.setTimeout(300_000);
  await arm(request, "empty", "^/posts\\?language=ua&");
  await untilApiHit(request, "/ua", "empty", 130_000);
  await sleep(3000);
  // The empty answer may need one more revalidation to reach the page.
  let body = "";
  for (let i = 0; i < 20 && (body === "" || storyLinks(body, "ua") > 0); i++) {
    if (i) await sleep(5000);
    body = await (await request.get("/ua")).text();
  }
  expect(storyLinks(body, "ua")).toBe(0);
  expect(body).toContain("Зведення оновлюється."); // the existing empty state
  await arm(request, "pass");
  let restored = 0;
  for (let i = 0; i < 30 && restored === 0; i++) {
    if (i) await sleep(5000);
    restored = storyLinks(await (await request.get("/ua")).text(), "ua");
  }
  expect(restored).toBeGreaterThan(5);
});

test("homepage: a timeout during revalidation keeps the last good page; the next request recovers", async ({ request }) => {
  test.setTimeout(300_000);
  const before = storyIds(await (await request.get("/en")).text(), "en");
  expect(before.length).toBeGreaterThan(5);
  const unchanged = (status: number, html: string) => {
    expect(status).toBe(200);
    expect(storyIds(html, "en")).toEqual(before); // never empty, never partial
  };
  await arm(request, "timeout", "^/posts\\?language=en&");
  await untilApiHit(request, "/en", "timeout", 130_000, unchanged);
  await sleep(7000); // the regeneration's 5 s API timeout has fired
  for (let i = 0; i < 3; i++) {
    const r = await request.get("/en");
    unchanged(r.status(), await r.text());
    await sleep(5000);
  }
  await arm(request, "pass");
  await untilApiHit(request, "/en", "pass", 130_000); // a later request retries against the API
  await sleep(3000);
  const fresh = await request.get("/en");
  expect(fresh.status()).toBe(200);
  expect(storyLinks(await fresh.text(), "en")).toBeGreaterThan(5);
});

test("topic page: a network failure during revalidation keeps the last good page; recovery", async ({ request }) => {
  test.setTimeout(900_000); // up to two 300 s revalidation windows
  const path = "/ua/topic/vulnerabilities";
  const before = storyIds(await (await request.get(path)).text(), "ua");
  expect(before.length).toBeGreaterThan(0);
  const unchanged = (status: number, html: string) => {
    expect(status).toBe(200);
    expect(storyIds(html, "ua")).toEqual(before);
  };
  await arm(request, "reset", "^/posts\\?language=ua&limit=200");
  await untilApiHit(request, path, "reset", 400_000, unchanged);
  await sleep(3000);
  for (let i = 0; i < 3; i++) {
    const r = await request.get(path);
    unchanged(r.status(), await r.text());
    await sleep(3000);
  }
  await arm(request, "pass");
  await untilApiHit(request, path, "pass", 400_000);
  await sleep(3000);
  const fresh = await request.get(path);
  expect(fresh.status()).toBe(200);
  expect(storyLinks(await fresh.text(), "ua")).toBeGreaterThan(0);
});

/** Article ids this server has most likely never rendered: the oldest in
 *  the API's list. A candidate already cached is skipped. */
async function coldArticles(request: APIRequestContext): Promise<string[]> {
  const r = await request.get(`${FAULT}/posts?language=en&limit=200&cached_only=1`);
  const items = ((await r.json()) as { items: { id: string; available_locales: string[] }[] }).items;
  return items.filter((p) => p.available_locales.includes("en")).map((p) => p.id).reverse();
}

for (const fault of ["error500", "timeout"] as const) {
  test(`article never rendered: ${fault} gives an error, is not cached as "not found", recovers`, async ({ request }) => {
    test.setTimeout(180_000);
    let id = "";
    let first;
    for (const candidate of await coldArticles(request)) {
      await arm(request, fault, `^/posts/${candidate}$`);
      first = await request.get(`/en/threat/${candidate}`);
      if (first.status() >= 500) {
        id = candidate;
        break;
      }
    }
    expect(id, "found an article this server had not rendered").not.toBe("");
    expect(await first!.text()).not.toContain("Brief not found");
    // Still failing while the fault lasts: no false "not found" was cached.
    const again = await request.get(`/en/threat/${id}`);
    expect(again.status()).toBeGreaterThanOrEqual(500);
    expect(await again.text()).not.toContain("Brief not found");
    await arm(request, "pass");
    const ok = await request.get(`/en/threat/${id}`);
    expect(ok.status()).toBe(200);
    const html = await ok.text();
    expect(html).not.toContain("Brief not found");
    expect(html).toMatch(/<h1[^>]*>[^<]{10,}/);
  });
}

test("a genuine 404 still renders \"Brief not found\"", async ({ request }) => {
  const r = await request.get("/en/threat/0000000000000000");
  expect(r.status()).toBe(200); // existing behaviour: the not-found UI, noindex
  const html = await r.text();
  expect(html).toContain("Brief not found");
  expect(html).toMatch(/<meta name="robots" content="noindex/);
});
