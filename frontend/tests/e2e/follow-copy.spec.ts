import { goHref, type GoPlacement } from "./helpers";
import { expect, test, type Locator } from "@playwright/test";

/**
 * Follow links and the method note read cleanly (2 Dec 2026): the footer and the
 * homepage band name the platform only (no @handles, t.me addresses or feed
 * paths), the cross-edition line names the other edition, and every link goes
 * to this edition's (or, on that line, the other edition's) real account.
 */
// Follow links go through the site's /go redirect (counted in aggregate), which
// forwards to the edition's account; go-redirect.spec.ts checks the landing.
const TELEGRAM = (ed: "en" | "ua", from: GoPlacement) => goHref("telegram", ed, from);
const THREADS = (ed: "en" | "ua", from: GoPlacement) => goHref("threads", ed, from);
const OTHER = { en: "ua", ua: "en" } as const;
const RAW = /@cyberalertx|t\.me\/|feed\.xml|threads\.(?:com|net)/;

const COPY = {
  en: {
    footer: ["Telegram", "Threads", "RSS feed"],
    other: "Ukrainian edition:",
    band: { heading: "Follow CyberAlertX", body: "Daily briefings on Telegram and Threads. The RSS feed includes every article.", labels: ["Telegram", "Threads", "RSS feed"] },
    method: { sources: "Sources in this edition", editions: "Languages", cadence: "Update frequency" },
    article: {
      heading: "Don't miss the next threat",
      body: "We post the threats that matter on Telegram and Threads, each with a link to its source.",
      labels: ["Telegram", "Threads"],
    },
  },
  ua: {
    footer: ["Telegram", "Threads", "RSS-стрічка"],
    other: "Англійська редакція:",
    band: {
      heading: "Стежте за CyberAlertX",
      body: "Щоденні добірки публікуємо в Telegram і Threads. У RSS доступні всі матеріали.",
      labels: ["Telegram-канал", "Threads", "RSS-стрічка"],
    },
    method: { sources: "Джерел у випуску", editions: "Мови", cadence: "Частота оновлення" },
    article: {
      heading: "Не пропустіть наступну загрозу",
      body: "Важливі загрози публікуємо в Telegram і Threads, кожну з посиланням на джерело.",
      labels: ["Telegram-канал", "Threads"],
    },
  },
} as const;

const text = async (l: Locator) => ((await l.textContent()) ?? "").replace(/\s+/g, " ").trim();
// The visible label only (the screen-reader "opens in a new tab" note is not shown).
const visibleLabels = (links: Locator) =>
  links.evaluateAll((as) =>
    as.map((a) =>
      Array.from(a.childNodes)
        .filter((n) => !(n instanceof HTMLElement && n.classList.contains("sr-only")))
        .map((n) => n.textContent ?? "")
        .join("")
        .replace(/\s+/g, " ")
        .trim(),
    ),
  );

for (const lang of ["en", "ua"] as const) {
  test.describe(`follow copy (${lang})`, () => {
    test("footer: platform names only, this edition's accounts", async ({ page }) => {
      await page.goto(`/${lang}`);
      const follow = page.getByTestId("footer-follow");
      const links = follow.getByRole("link");
      expect(await visibleLabels(links)).toEqual(COPY[lang].footer);
      expect(await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")))).toEqual([
        TELEGRAM(lang, "footer"),
        THREADS(lang, "footer"),
        `/${lang}/feed.xml`,
      ]);
      expect(await follow.innerText()).not.toMatch(RAW);
    });

    test("footer: the other edition's line, without handles", async ({ page }) => {
      await page.goto(`/${lang}`);
      const other = page.getByTestId("footer-other-edition");
      expect(await text(other)).toMatch(new RegExp(`^${COPY[lang].other}`));
      const links = other.getByRole("link");
      expect(await visibleLabels(links)).toEqual(["Telegram", "Threads"]);
      expect(await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")))).toEqual([
        TELEGRAM(OTHER[lang], "footer"),
        THREADS(OTHER[lang], "footer"),
      ]);
      expect(await other.innerText()).not.toMatch(RAW);
      // Screen readers still hear which edition these accounts belong to.
      await expect(links.first()).toHaveAccessibleName(new RegExp(COPY[lang].other.replace(":", "")));
    });

    test("homepage band: heading, body and three clear buttons", async ({ page }) => {
      await page.goto(`/${lang}`);
      const band = page.locator('section[aria-labelledby="follow-heading"]');
      await expect(band.locator("#follow-heading")).toHaveText(COPY[lang].band.heading);
      await expect(band.locator("p").first()).toHaveText(COPY[lang].band.body);
      const links = band.getByRole("link");
      expect(await visibleLabels(links)).toEqual([...COPY[lang].band.labels]);
      expect(await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")))).toEqual([
        TELEGRAM(lang, "homepage"),
        THREADS(lang, "homepage"),
        `/${lang}/feed.xml`,
      ]);
      expect(await band.innerText()).not.toMatch(RAW);
      for (const a of await links.all()) {
        const b = await a.boundingBox();
        expect(b && b.height).toBeGreaterThanOrEqual(44);
      }
    });

    test("article end: follow prompt for this edition, counted with the story", async ({ page }) => {
      await page.goto(`/${lang}`);
      const first = page.locator(`#feed article a[href^="/${lang}/threat/"]`).first();
      test.skip((await first.count()) === 0, "feed has no articles in this environment");
      const href = (await first.getAttribute("href"))!;
      const story = href.split("/").pop()!;
      await page.goto(href);
      const box = page.getByTestId("article-follow");
      await expect(box.locator("#article-follow-heading")).toHaveText(COPY[lang].article.heading);
      await expect(box.locator("p").first()).toHaveText(COPY[lang].article.body);
      const links = box.getByRole("link");
      expect(await visibleLabels(links)).toEqual([...COPY[lang].article.labels]);
      expect(await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")))).toEqual([
        goHref("telegram", lang, "article", story),
        goHref("threads", lang, "article", story),
      ]);
      expect(await box.innerText()).not.toMatch(RAW);
      for (const a of await links.all()) {
        const b = await a.boundingBox();
        expect(b && b.height).toBeGreaterThanOrEqual(44);
      }
    });

    test("method note: approved wording and labels", async ({ page }) => {
      await page.goto(`/${lang}`);
      const section = page.locator('section[aria-labelledby="method-heading"]');
      const terms = (await section.locator("dt").allTextContents()).map((t) => t.trim());
      expect(terms).toEqual([COPY[lang].method.sources, COPY[lang].method.editions, COPY[lang].method.cadence]);
      const body = await text(section.locator("p").first());
      if (lang === "ua") {
        expect(body).toBe(
          "Ми відстежуємо профільні медіа та офіційні повідомлення з кібербезпеки, зіставляємо публікації про одну подію й оцінюємо рівень загрози за єдиними критеріями. У кожному матеріалі пояснюємо, що сталося й кого це стосується, відокремлюємо підтверджені факти від заяв та позначаємо, що ще залишається невідомим. Усі матеріали містять посилання на джерела.",
        );
        expect(body).not.toMatch(/бюлетен/);
      } else {
        expect(body).toMatch(/^We monitor specialist security media and official cybersecurity notices/);
      }
    });
  });
}

/**
 * The mobile menu named the Threads row "Threads @cyberalertx" (2 Dec 2026).
 * At phone widths the drawer lists the same platform names as the footer, and
 * on desktop the header icons show no text at all; in every case the hrefs
 * still go to this edition's accounts and external links still say they open
 * a new tab.
 */
const DRAWER = { en: ["Telegram", "Threads", "RSS feed"], ua: ["Telegram", "Threads", "RSS-стрічка"] } as const;
const NEW_TAB = { en: /opens in a new tab/, ua: /відкриється в новій вкладці/ } as const;

for (const width of [390, 430]) {
  for (const lang of ["en", "ua"] as const) {
    test(`mobile menu at ${width}px: platform names only (${lang})`, async ({ page }) => {
      await page.setViewportSize({ width, height: 860 });
      await page.goto(`/${lang}`);
      await page.getByTestId("menu-button").click();
      const secondary = page.getByTestId("menu-secondary");
      await expect(secondary).toBeVisible();
      const links = secondary.getByRole("link");
      expect(await visibleLabels(links)).toEqual([...DRAWER[lang]]);
      expect(await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")))).toEqual([
        TELEGRAM(lang, "menu"),
        THREADS(lang, "menu"),
        `/${lang}/feed.xml`,
      ]);
      expect(await secondary.innerText()).not.toMatch(RAW);
      for (const i of [0, 1]) {
        await expect(links.nth(i)).toHaveAttribute("target", "_blank");
        await expect(links.nth(i)).toHaveAttribute("rel", /noopener/);
        await expect(links.nth(i)).toHaveAccessibleName(NEW_TAB[lang]);
      }
      await expect(links.nth(2)).not.toHaveAttribute("target", "_blank");
      // Keyboard: the follow rows are reachable and the menu still closes on Escape.
      await links.nth(1).focus();
      await expect(links.nth(1)).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(secondary).toBeHidden();
      // The whole open-able chrome (header, drawer, footer) shows no raw handle or path.
      await page.getByTestId("menu-button").click();
      for (const sel of ["header", "body > footer"]) {
        expect(await page.locator(sel).first().innerText()).not.toMatch(RAW);
      }
    });
  }
}

for (const lang of ["en", "ua"] as const) {
  test(`desktop header: follow icons carry names, not handles (${lang})`, async ({ page }) => {
    await page.setViewportSize({ width: 1360, height: 900 });
    await page.goto(`/${lang}`);
    const header = page.locator("header").first();
    expect(await header.innerText()).not.toMatch(RAW);
    // The header icons (the closed mobile menu's rows also live in <header>).
    const icon = (ch: string) => header.locator(`a[data-follow="${ch}"]`).filter({ visible: true });
    await expect(icon("threads")).toHaveAttribute("href", THREADS(lang, "header"));
    await expect(icon("threads")).not.toHaveAttribute("title", RAW);
    await expect(icon("telegram")).toHaveAttribute("href", TELEGRAM(lang, "header"));
    await expect(icon("rss")).toHaveAttribute("href", `/${lang}/feed.xml`);
  });
}
