import { ArrowUpRight } from "lucide-react";
import { ChannelIcon } from "@/components/brand/SocialIcons";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/i18n";
import { FOLLOW_ORDER, followHref, type FollowChannel, type FollowPlacement } from "@/lib/site";
import type { Locale } from "@/lib/types";

/**
 * Where a reader can follow one edition: Telegram, Threads, RSS — always the
 * accounts of the edition being read. Telegram and Threads hrefs are the
 * site's `/go/<platform>?ed=&from=` redirect (`followHref`), which counts the
 * click in aggregate and forwards to the account; labels are unchanged.
 * Visible text is a platform name only (`follow_labels`, `follow_band_labels`,
 * `follow_name`); handles, t.me addresses and feed paths never appear as text.
 * Three presentations of the same list:
 *
 *   icons   — header bar: 40px icon buttons; the visible label is the
 *             platform icon, the accessible name the full channel name.
 *   list    — mobile menu: icon and `follow_labels` name, 48px rows.
 *   buttons — homepage band: outlined buttons named by platform (no handle or URL line).
 *
 * External links open in a new tab and say so to screen readers. Nothing is
 * embedded: these are plain links.
 */
export function FollowLinks({
  lang,
  variant,
  className,
  itemClassName,
  placement,
  story,
  channels = FOLLOW_ORDER,
}: {
  lang: Locale;
  variant: "icons" | "list" | "buttons";
  className?: string;
  itemClassName?: string;
  /** Recorded with the click; defaults by variant (icons → header,
   *  list → menu, buttons → homepage). */
  placement?: FollowPlacement;
  /** The article the links sit on, recorded with the click. */
  story?: string;
  /** Which channels to list, in display order (all three by default). */
  channels?: readonly FollowChannel[];
}) {
  return (
    <ul className={className}>
      {channels.map((ch) => (
        <li key={ch}>
          <FollowLink
            lang={lang}
            channel={ch}
            variant={variant}
            className={itemClassName}
            placement={placement}
            story={story}
          />
        </li>
      ))}
    </ul>
  );
}

const DEFAULT_PLACEMENT: Record<"icons" | "list" | "buttons", FollowPlacement> = {
  icons: "header",
  list: "menu",
  buttons: "homepage",
};

export function FollowLink({
  lang,
  channel,
  variant,
  className,
  placement,
  story,
}: {
  lang: Locale;
  channel: FollowChannel;
  variant: "icons" | "list" | "buttons";
  className?: string;
  placement?: FollowPlacement;
  story?: string;
}) {
  const s = strings(lang);
  const where = placement ?? DEFAULT_PLACEMENT[variant];
  const href = followHref(channel, lang, where, story);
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
        <span>{s.follow_labels[channel]}</span>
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
      <span className="min-w-0 flex-1 text-[0.9375rem] font-semibold leading-tight">{s.follow_band_labels[channel]}</span>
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
