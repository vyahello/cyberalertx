/**
 * Cached article 404s are invalidated right after they are cached
 * (lib/missingEditions.ts, OPEN_ISSUES O89).
 *
 * Next 15 regenerates a stale cached 404 with the 404 status still on the
 * response, so an edition that appears after its 404 was cached gets a
 * not-found head (noindex, no canonical) over the real article. The fix
 * keeps a 404 from ever being served stale. These tests check the recorder
 * and the wiring; the end-to-end replay against a real `next start` is in
 * docs/release/OPEN_ISSUES.md (O89).
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import {
  ARTICLE_PATH_RE,
  FLUSH_DELAY_MS,
  rememberMissingEdition,
  takeMissingEditions,
} from "../../lib/missingEditions";

const root = path.join(__dirname, "..", "..");
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

test.beforeEach(() => {
  takeMissingEditions();
});

test("only article paths are recorded", () => {
  expect(ARTICLE_PATH_RE.test("/ua/threat/abcdef0123456789")).toBe(true);
  for (const bad of ["/de/threat/abcdef0123456789", "/ua/threat/ABC", "/ua/threat/abcdef0123456789/x", "/ua"]) {
    expect(ARTICLE_PATH_RE.test(bad), bad).toBe(false);
  }
  let flushes = 0;
  rememberMissingEdition("/ua/threat/not-a-fingerprint", async () => { flushes++; });
  expect(takeMissingEditions()).toEqual([]);
  expect(flushes).toBe(0);
});

test("several 404s in a burst make one invalidation request for all of them", async () => {
  let flushes = 0;
  let seen: string[] = [];
  const flush = async () => {
    flushes++;
    seen = takeMissingEditions();
  };
  rememberMissingEdition("/ua/threat/abcdef0123456789", flush);
  rememberMissingEdition("/en/threat/0123456789abcdef", flush);
  rememberMissingEdition("/ua/threat/abcdef0123456789", flush);
  expect(flushes).toBe(0); // not before the 404 is in the cache
  await wait(FLUSH_DELAY_MS + 300);
  expect(flushes).toBe(1);
  expect(seen.sort()).toEqual(["/en/threat/0123456789abcdef", "/ua/threat/abcdef0123456789"]);
  expect(takeMissingEditions()).toEqual([]);
});

test("a later 404 schedules a new request", async () => {
  let flushes = 0;
  const flush = async () => { flushes++; takeMissingEditions(); };
  rememberMissingEdition("/ua/threat/abcdef0123456789", flush);
  await wait(FLUSH_DELAY_MS + 300);
  rememberMissingEdition("/ua/threat/abcdef0123456789", flush);
  await wait(FLUSH_DELAY_MS + 300);
  expect(flushes).toBe(2);
});

test("a failed invalidation request is logged, never thrown into a render", async () => {
  const errors: string[] = [];
  const orig = console.error;
  console.error = (msg: unknown) => { errors.push(String(msg)); };
  try {
    rememberMissingEdition("/ua/threat/abcdef0123456789", async () => { throw new Error("ECONNREFUSED"); });
    await wait(FLUSH_DELAY_MS + 300);
  } finally {
    console.error = orig;
  }
  expect(errors.join("\n")).toContain("[missing-editions] invalidation request failed: ECONNREFUSED");
});

test("the article page records the path before notFound(), and the handler refuses proxied requests", () => {
  const page = readFileSync(path.join(root, "app/[locale]/threat/[id]/page.tsx"), "utf8");
  expect(page).toMatch(
    /if \(view\.kind === "missing"\) \{[\s\S]*?rememberMissingEdition\(`\/\$\{locale\}\/threat\/\$\{id\}`\);\s*notFound\(\);/,
  );
  const route = readFileSync(path.join(root, "app/internal/missing-editions/route.ts"), "utf8");
  expect(route).toContain('req.headers.get("x-real-ip")');
  expect(route).toContain("revalidatePath(p)");
  expect(route).not.toMatch(/req\.(json|text|formData)\(/); // takes no input
});
