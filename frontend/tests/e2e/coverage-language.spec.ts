import { expect, test, type Page } from "@playwright/test";

/**
 * "Also covered by" shows headlines only in the edition's language
 * (26 Nov 2026: the English 1Password page listed dev.ua's Ukrainian headline,
 * the Ukrainian page The Hacker News' English one). English edition: English
 * coverage only. Ukrainian edition: Ukrainian headlines; English coverage as
 * the outlet's name and "англійською", never the English headline.
 */
const ONE_PASSWORD = "29838573f890e4f7";
const CYRILLIC = /[Ѐ-ӿ]/;
const LATIN_WORDS = /[A-Za-z]{3,}(?:\s+[A-Za-z]{2,}){2,}/; // a phrase of English words

async function coverageRows(page: Page): Promise<{ text: string; note: string }[]> {
  const items = page.locator("#sec-sources").locator("xpath=..").locator("li");
  const out: { text: string; note: string }[] = [];
  for (const li of await items.all()) {
    const text = (await li.innerText()).trim();
    const link = (await li.locator("a").first().innerText()).trim();
    out.push({ text, note: text.slice(link.length).replace(/^\s*—\s*/, "").trim() });
  }
  return out;
}

async function articleHrefs(page: Page, lang: "en" | "ua", n: number): Promise<string[]> {
  await page.goto(`/${lang}`);
  const hrefs = await page.locator(`a[href^="/${lang}/threat/"]`).evaluateAll((as) =>
    as.map((a) => a.getAttribute("href") ?? ""),
  );
  return [...new Set(hrefs)].slice(0, n);
}

test("the English 1Password page lists no Ukrainian coverage", async ({ page }) => {
  const res = await page.goto(`/en/threat/${ONE_PASSWORD}`);
  test.skip(!res || res.status() !== 200, "the 1Password article is not in this data set");
  const rows = await coverageRows(page);
  for (const r of rows) expect(r.text).not.toMatch(CYRILLIC);
  expect(rows.some((r) => r.text.startsWith("dev.ua"))).toBe(false);
});

test("the Ukrainian 1Password page shows no English coverage headline", async ({ page }) => {
  const res = await page.goto(`/ua/threat/${ONE_PASSWORD}`);
  test.skip(!res || res.status() !== 200, "the 1Password article is not in this data set");
  const rows = await coverageRows(page);
  const thn = rows.find((r) => r.text.startsWith("The Hacker News"));
  if (thn) expect(thn.note).toBe("англійською");
  for (const r of rows) expect(r.note).not.toMatch(LATIN_WORDS);
});

for (const lang of ["en", "ua"] as const) {
  test(`coverage headlines are in the edition's language on every article sampled (${lang})`, async ({ page }) => {
    test.setTimeout(120_000); // eight article pages, rendered cold on a fresh server
    for (const href of await articleHrefs(page, lang, 8)) {
      await page.goto(href);
      for (const r of await coverageRows(page)) {
        if (lang === "en") expect(r.text, href).not.toMatch(CYRILLIC);
        else if (r.note !== "англійською") expect(r.note, href).toMatch(CYRILLIC);
      }
    }
  });
}
