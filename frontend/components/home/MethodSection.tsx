import { strings } from "@/lib/i18n";
import type { Locale, LocalizedThreatPost, SourceTier } from "@/lib/types";

interface Props {
  posts: LocalizedThreatPost[];
  lang: Locale;
}

const TIER_RANK: Record<SourceTier, number> = { trusted: 0, verified: 1, unverified: 2 };

/**
 * How the publication works, with side facts taken from the edition itself:
 * which outlets the stories on this page came from, and how often the
 * pipeline really runs. No reader counts, no claims we can't show.
 */
export function MethodSection({ posts, lang }: Props) {
  const s = strings(lang);
  const outlets = new Map<string, { tier: SourceTier; count: number }>();
  for (const p of posts) {
    const prev = outlets.get(p.source);
    outlets.set(p.source, {
      tier: prev ? (TIER_RANK[p.source_tier] < TIER_RANK[prev.tier] ? p.source_tier : prev.tier) : p.source_tier,
      count: (prev?.count ?? 0) + 1,
    });
  }
  const list = Array.from(outlets.entries()).sort(
    (a, b) => b[1].count - a[1].count || a[0].localeCompare(b[0]),
  );

  return (
    <section aria-labelledby="method-heading" className="page mt-section enter">
      <div className="grid gap-x-gutter gap-y-10 border-t border-line pt-10 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <h2 id="method-heading" className="t-section text-ink">
            {s.method_heading}
          </h2>
          <p className="mt-4 max-w-[62ch] text-[1.0625rem] leading-relaxed text-ink-muted">{s.method_body}</p>
          <dl className="mt-8 grid grid-cols-2 gap-x-6 gap-y-5 font-sans sm:grid-cols-3">
            <div>
              <dt className="t-kicker text-ink-faint">{s.method_sources}</dt>
              <dd className="mt-1.5 text-[1.5rem] font-bold leading-none text-ink tnum">{s.method_sources_value(list.length)}</dd>
            </div>
            <div>
              <dt className="t-kicker text-ink-faint">{s.method_editions}</dt>
              <dd className="mt-1.5 text-[0.9375rem] font-semibold text-ink">English · Українська</dd>
            </div>
            <div className="col-span-2 sm:col-span-1">
              <dt className="t-kicker text-ink-faint">{s.method_cadence}</dt>
              <dd className="mt-1.5 text-[0.9375rem] font-semibold text-ink">{s.method_cadence_value}</dd>
            </div>
          </dl>
        </div>

        {list.length > 0 && (
          <div className="lg:col-span-5">
            <h3 className="t-kicker text-ink-faint">{s.method_outlets_heading}</h3>
            <ul className="mt-3 grid gap-x-8 font-sans text-small sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
              {list.map(([name, { tier, count }]) => (
                <li key={name} className="flex items-baseline justify-between gap-4 border-b border-line py-2">
                  <span className="text-ink">
                    {name}
                    <span className="sr-only">, {s.mark_trust[tier]}</span>
                  </span>
                  <span className="text-ink-faint tnum">{count}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}
