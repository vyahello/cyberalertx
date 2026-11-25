import { ArrowUpRight } from "lucide-react";
import { ChannelIcon } from "@/components/brand/SocialIcons";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { FOLLOW_ORDER, THREADS_HANDLES, followUrl, type FollowChannel } from "@/lib/site";
import type { Locale } from "@/lib/types";

/**
 * Where a reader can follow one edition: Telegram, Threads, RSS — always the
 * accounts of the edition being read (EN → @cyberalertx, UA →
 * @cyberalertx_ua). Three presentations of the same list:
 *
 *   icons   — header bar: 40px icon buttons; the visible label is the
 *             platform icon, the accessible name the full channel name.
 *   list    — mobile menu: icon and label, 48px rows.
 *   buttons — homepage band and footer: outlined buttons with a handle line.
 *
 * External links open in a new tab and say so to screen readers. Nothing is
 * embedded: these are plain links.
 */
export function FollowLinks({
  lang,
  variant,
  className,
  itemClassName,
}: {
  lang: Locale;
  variant: "icons" | "list" | "buttons";
  className?: string;
  itemClassName?: string;
}) {
  return (
    <ul className={className}>
      {FOLLOW_ORDER.map((ch) => (
        <li key={ch}>
          <FollowLink lang={lang} channel={ch} variant={variant} className={itemClassName} />
        </li>
      ))}
    </ul>
  );
}

export function FollowLink({
  lang,
  channel,
  variant,
  className,
}: {
  lang: Locale;
  channel: FollowChannel;
  variant: "icons" | "list" | "buttons";
  className?: string;
}) {
  const s = strings(lang);
  const href = followUrl(channel, lang);
  const external = channel !== "rss";
  const ext = external ? { target: "_blank", rel: "noopener noreferrer" } : {};
  const newTab = external ? <span className="sr-only"> ({s.new_tab})</span> : null;

  if (variant === "icons") {
    return (
      <a
        href={href}
        {...ext}
        title={s.follow_name[channel]}
        data-follow={channel}
        className={cn(
          "inline-flex h-10 w-10 items-center justify-center rounded-full text-ink-muted transition-colors duration-150",
          "hover:bg-ground-high hover:text-ink",
          className,
        )}
      >
        <ChannelIcon channel={channel} className="text-[1.125rem]" />
        <span className="sr-only">{s.follow_name[channel]}</span>
        {newTab}
      </a>
    );
  }

  if (variant === "list") {
    return (
      <a
        href={href}
        {...ext}
        data-follow={channel}
        className={cn(
          "inline-flex min-h-[48px] items-center gap-3 font-sans text-[1rem] font-semibold text-ink transition-colors duration-150 hover:text-signal-hover",
          className,
        )}
      >
        <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-ground-high text-ink" aria-hidden>
          <ChannelIcon channel={channel} />
        </span>
        <span>
          {channel === "rss" ? s.subscribe_rss : s.follow_short[channel]}
          {channel === "threads" && (
            <span className="ml-2 font-normal text-ink-faint">{THREADS_HANDLES[lang]}</span>
          )}
        </span>
        {newTab}
      </a>
    );
  }

  return (
    <a
      href={href}
      {...ext}
      data-follow={channel}
      className={cn(
        "group inline-flex min-h-[48px] w-full items-center gap-3 rounded-md border border-line bg-ground-raised px-4 py-2.5",
        "font-sans text-ink transition-colors duration-150 hover:border-signal/60 hover:bg-ground-high",
        className,
      )}
    >
      <ChannelIcon channel={channel} className="text-[1.25rem]" />
      <span className="min-w-0 flex-1 leading-tight">
        <span className="block text-[0.9375rem] font-semibold">
          {channel === "rss" ? s.subscribe_rss : channel === "telegram" ? s.subscribe_telegram : s.follow_short.threads}
        </span>
        <span className="block truncate text-small text-ink-faint">
          {channel === "rss" ? `/${lang}/feed.xml` : channel === "threads" ? THREADS_HANDLES[lang] : `t.me/${href.split("/").pop()}`}
        </span>
      </span>
      {external && (
        <ArrowUpRight
          aria-hidden
          className="h-4 w-4 shrink-0 text-ink-faint transition-colors group-hover:text-signal-hover"
        />
      )}
      {newTab}
    </a>
  );
}
