import { FollowLinks } from "@/components/layout/FollowLinks";
import { strings } from "@/lib/i18n";
import type { Locale } from "@/lib/types";

/**
 * Where to follow this edition, as a band between the feed and the method
 * note: Telegram, Threads and RSS of this edition, each a clear button named
 * by its platform (the link itself goes to this edition's account).
 */
export function FollowBand({ lang }: { lang: Locale }) {
  const s = strings(lang);
  return (
    <section aria-labelledby="follow-heading" className="page mt-section enter">
      <div className="panel grid gap-6 p-6 sm:p-8 lg:grid-cols-12 lg:items-center">
        <div className="lg:col-span-5">
          <h2 id="follow-heading" className="t-section text-ink">
            {s.follow_band_heading}
          </h2>
          <p className="mt-3 max-w-[48ch] text-[0.9375rem] leading-relaxed text-ink-muted">{s.follow_band_body}</p>
        </div>
        <FollowLinks lang={lang} variant="buttons" className="grid gap-3 sm:grid-cols-3 lg:col-span-7" />
      </div>
    </section>
  );
}
