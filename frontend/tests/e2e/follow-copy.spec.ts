import { expect, test, type Locator } from "@playwright/test";

/**
 * Follow links and the method note read cleanly (2 Dec 2026): the footer and the
 * homepage band name the platform only (no @handles, t.me addresses or feed
 * paths), the cross-edition line names the other edition, and every link goes
 * to this edition's (or, on that line, the other edition's) real account.
 */
const TELEGRAM = { en: "https://t.me/cyberalertx_en", ua: "https://t.me/cyberalertx_ua" } as const;
const THREADS = { en: "https://www.threads.com/@cyberalertx", ua: "https://www.threads.com/@cyberalertx_ua" } as const;
const OTHER = { en: "ua", ua: "en" } as const;
const RAW = /@cyberalertx|t\.me\/|feed\.xml|threads\.(?:com|net)/;

const COPY = {
  en: {
    footer: ["Telegram", "Threads", "RSS feed"],
    other: "Ukrainian edition:",
    band: { heading: "Follow CyberAlertX", body: "Daily briefings on Telegram and Threads. The RSS feed includes every article.", labels: ["Telegram", "Threads", "RSS feed"] },
    method: { sources: "Sources in this edition", editions: "Languages", cadence: "Update frequency" },
  },
  ua: {
    footer: ["Telegram", "Threads", "RSS-стрічка"],
    other: "Англійська редакція:",
    band: {
      heading: "Читайте CyberAlertX у соцмережах",
      body: "Щоденні добірки публікуємо в Telegram і Threads. У RSS доступні всі матеріали.",
      labels: ["Telegram-канал", "Threads", "RSS-стрічка"],
    },
    method: { sources: "Джерел у зведенні", editions: "Мови", cadence: "Частота оновлення" },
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
        TELEGRAM[lang],
        THREADS[lang],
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
        TELEGRAM[OTHER[lang]],
        THREADS[OTHER[lang]],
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
        TELEGRAM[lang],
        THREADS[lang],
        `/${lang}/feed.xml`,
      ]);
      expect(await band.innerText()).not.toMatch(RAW);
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
          "Ми відстежуємо профільні медіа та офіційні повідомлення з кібербезпеки, зіставляємо публікації про одну подію й оцінюємо рівень загрози за єдиними критеріями. У кожному матеріалі пояснюємо, що сталося і кого це стосується, відокремлюємо підтверджені факти від заяв та позначаємо, що ще залишається невідомим. Усі матеріали містять посилання на джерела.",
        );
        expect(body).not.toMatch(/бюлетен/);
      } else {
        expect(body).toMatch(/^We monitor specialist security media and official cybersecurity notices/);
      }
    });
  });
}
