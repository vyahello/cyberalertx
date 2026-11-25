import Link from "next/link";
import { ChannelIcon } from "@/components/brand/SocialIcons";
import { ObfuscatedEmail } from "./ObfuscatedEmail";
import { Wordmark } from "./Wordmark";
import { strings } from "@/lib/i18n";
import { FOLLOW_ORDER, THREADS_HANDLES, followUrl } from "@/lib/site";
import { TOPIC_SLUGS } from "@/lib/topics";
import type { Locale } from "@/lib/types";

/**
 * The close of every page, a tone below the page: the wordmark and what the
 * publication is; the sections; both editions; Follow — Telegram, Threads
 * and RSS of the edition being read, then the other edition's accounts —
 * and contact. Labels follow the edition's language.
 */
export function SiteFooter({ lang }: { lang: Locale }) {
  const s = strings(lang);
  const other: Locale = lang === "en" ? "ua" : "en";
  const linkClass =
    "inline-flex min-h-[44px] items-center gap-2 text-[0.9375rem] text-ink-muted transition-colors duration-150 hover:text-ink";
  const headClass = "t-kicker text-ink-faint";

  return (
    <footer className="mt-section border-t border-line bg-ground-sunk">
      <div className="page pt-12 sm:pt-16 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
        <div className="grid gap-x-gutter gap-y-10 lg:grid-cols-12">
          <div className="flex flex-col gap-4 lg:col-span-4">
            <Link
              href={`/${lang}`}
              prefetch={false}
              aria-label={`${s.brand} — ${s.nav_latest}`}
              data-testid="footer-logo"
              className="inline-flex min-h-[44px] items-center self-start text-[1.5rem] text-ink"
            >
              <Wordmark />
            </Link>
            <p className="max-w-[40ch] text-[0.9375rem] leading-relaxed text-ink-muted">{s.footer_note}</p>
          </div>

          <div className="grid grid-cols-2 gap-x-gutter gap-y-8 sm:grid-cols-4 lg:col-span-8">
            <div>
              <h2 className={headClass}>{s.footer_sections}</h2>
              <ul className="mt-2">
                <li>
                  <Link href={`/${lang}`} prefetch={false} className={linkClass}>
                    {s.nav_latest}
                  </Link>
                </li>
                {TOPIC_SLUGS.map((slug) => (
                  <li key={slug}>
                    <Link href={`/${lang}/topic/${slug}`} prefetch={false} className={linkClass}>
                      {s.topic[slug].name}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h2 className={headClass}>{s.footer_editions}</h2>
              <ul className="mt-2">
                <li>
                  <Link
                    href="/en"
                    prefetch={false}
                    hrefLang="en"
                    aria-current={lang === "en" ? "true" : undefined}
                    className={linkClass}
                  >
                    English
                  </Link>
                </li>
                <li>
                  <Link
                    href="/ua"
                    prefetch={false}
                    hrefLang="uk"
                    aria-current={lang === "ua" ? "true" : undefined}
                    className={linkClass}
                  >
                    Українська
                  </Link>
                </li>
              </ul>
            </div>

            <div className="col-span-2 sm:col-span-1" data-testid="footer-follow">
              <h2 className={headClass}>{s.footer_follow}</h2>
              <ul className="mt-2">
                {FOLLOW_ORDER.map((ch) => {
                  const external = ch !== "rss";
                  return (
                    <li key={ch}>
                      <a
                        href={followUrl(ch, lang)}
                        data-follow={ch}
                        {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
                        className={linkClass}
                      >
                        <ChannelIcon channel={ch} className="text-ink-faint" />
                        <span>
                          {ch === "telegram" ? s.subscribe_telegram : ch === "rss" ? s.subscribe_rss : s.follow_short.threads}
                          {ch === "threads" && <span className="ml-1.5 text-ink-faint">{THREADS_HANDLES[lang]}</span>}
                        </span>
                        {external && <span className="sr-only"> ({s.new_tab})</span>}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </div>

            <div className="col-span-2 sm:col-span-1">
              <h2 className={headClass}>{s.footer_contact}</h2>
              <ObfuscatedEmail className={`${linkClass} mt-2`} />
            </div>
          </div>
        </div>

        <div className="mt-12 flex flex-col gap-3 border-t border-line pt-6 sm:flex-row sm:items-center sm:justify-between">
          <p className="font-sans text-small text-ink-faint">{s.footer_rights}</p>
          <p className="flex flex-wrap items-center gap-x-1 font-sans text-small text-ink-faint" data-testid="footer-other-edition">
            <span>{s.follow_other_edition}:</span>
            {(["telegram", "threads"] as const).map((ch, i) => (
              <span key={ch} className="inline-flex items-center">
                {i > 0 && <span aria-hidden className="px-1">·</span>}
                <a
                  href={followUrl(ch, other)}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-follow={ch}
                  data-edition={other}
                  className="inline-flex min-h-[44px] items-center gap-1.5 text-ink-muted underline decoration-line-strong underline-offset-4 transition-colors hover:text-ink"
                >
                  {ch === "threads" ? `Threads ${THREADS_HANDLES[other]}` : `Telegram t.me/cyberalertx_${other}`}
                  <span className="sr-only"> ({s.new_tab})</span>
                </a>
              </span>
            ))}
          </p>
        </div>
      </div>
    </footer>
  );
}
