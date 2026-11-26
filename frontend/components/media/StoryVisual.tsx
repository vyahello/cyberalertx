import { editionIllustration } from "@/lib/illustration";
import { Newspaper } from "lucide-react";
import { TOPIC_ICON } from "@/components/marks/CategoryKicker";
import { TOPIC_TEXT, topicOf } from "@/lib/presentation";
import type { Locale, LocalizedThreatPost } from "@/lib/types";

type Variant = "preview" | "og" | "article";
const SIZE: Record<Variant, { width: number; height: number; aspect: string }> = {
  preview: { width: 640, height: 360, aspect: "aspect-[16/9]" },
  og: { width: 1200, height: 630, aspect: "aspect-[40/21]" },
  article: { width: 1600, height: 900, aspect: "aspect-[16/9]" },
};

interface Props {
  post: LocalizedThreatPost;
  lang: Locale;
  variant: Variant;
  eager?: boolean;
  className?: string;
}

/**
 * The story's canonical illustration (the same asset Telegram attaches), or
 * the branded pending visual while it is being rendered. Explicit width,
 * height and aspect ratio: no layout shift either way. Never a publisher's
 * image.
 */
export function StoryVisual({ post, lang, variant, eager = false, className = "" }: Props) {
  const { width, height, aspect } = SIZE[variant];
  const ill = editionIllustration(post, lang);
  const cls = `block h-auto w-full bg-ground-raised object-cover ${aspect} ${className}`;
  if (!ill) {
    // No validated illustration: a neutral mark of the story's kind, never a
    // stand-in picture and never someone else's image.
    const topic = topicOf(post);
    const Icon = topic ? TOPIC_ICON[topic] : Newspaper;
    return (
      <span
        data-testid="visual-fallback"
        aria-hidden
        className={`flex items-center justify-center rounded-[inherit] bg-ground-raised ${aspect} ${className}`}
      >
        <Icon className={`h-1/4 w-1/4 ${topic ? TOPIC_TEXT[topic] : "text-ink-faint"} opacity-70`} strokeWidth={1.75} />
      </span>
    );
  }
  const base = `/media/${ill.asset_id}/${variant}`;
  return (
    <picture>
      <source type="image/avif" srcSet={`${base}.avif`} />
      <source type="image/webp" srcSet={`${base}.webp`} />
      <img
        src={`${base}.png`}
        width={width}
        height={height}
        alt={ill.alt[lang] ?? ""}
        loading={eager ? "eager" : "lazy"}
        decoding="async"
        className={cls}
      />
    </picture>
  );
}
