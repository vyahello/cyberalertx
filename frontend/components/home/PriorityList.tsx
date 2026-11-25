import Link from "next/link";
import { ArrowDown } from "lucide-react";
import { StoryCard } from "@/components/feed/StoryCard";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import type { Locale, LocalizedThreatPost } from "@/lib/types";

interface Props {
  posts: LocalizedThreatPost[];
  lang: Locale;
  className?: string;
}

/**
 * The next most significant stories after the lead, beside it on wide
 * screens and under it on phones: severity and status first, the headline,
 * when and who, a small illustration. Built to be scanned in five seconds.
 */
export function PriorityList({ posts, lang, className }: Props) {
  const s = strings(lang);
  if (posts.length === 0) return null;

  return (
    <section aria-labelledby="priority-heading" className={cn("min-w-0", className)}>
      <div className="flex items-center justify-between gap-4 border-b border-line pb-3">
        <h2 id="priority-heading" className="font-serif text-[1.1875rem] font-semibold tracking-[-0.01em] text-ink">
          {s.section_priority}
        </h2>
        <Link
          href="#feed"
          className="inline-flex min-h-[44px] shrink-0 items-center gap-1 font-sans text-small font-semibold text-signal-hover hover:text-ink"
        >
          {s.priority_all}
          <ArrowDown className="h-3.5 w-3.5" aria-hidden />
        </Link>
      </div>
      <ol className="divide-y divide-line">
        {posts.map((post) => (
          <li key={post.id}>
            <StoryCard post={post} lang={lang} layout="compact" level={3} />
          </li>
        ))}
      </ol>
    </section>
  );
}
