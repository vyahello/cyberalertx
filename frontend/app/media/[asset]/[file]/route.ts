/**
 * GET /media/{asset_id}/{variant}.{png|webp|avif}
 *
 * Public, stable URL for an editorial illustration's platform variants. Every
 * variant is cut from the one stored source with an attention-based crop —
 * never stretched — so OG, Telegram and Threads share the same artwork.
 * Drawing and the on-disk copy: lib/media/variants.ts.
 */
import { ASSET_ID_RE, fetchIllustration } from "@/lib/media/illustration";
import { SIZES, TYPES, illustrationVariant, type Format } from "@/lib/media/variants";

export const runtime = "nodejs";
// The source is asked for again after an hour, so a withdrawn illustration
// (status no longer validated) stops being served even when a finished copy
// is on disk; the bytes themselves never change.
export const revalidate = 3600;

// A miss must not be kept by the CDN: the asset id is a content hash, so the
// same URL can be requested a moment before its file is written (a page that
// names a new illustration) and must start working as soon as it exists.
const notFound = () =>
  new Response("Not found", { status: 404, headers: { "Cache-Control": "no-store" } });

export async function GET(
  _req: Request,
  { params }: { params: Promise<{ asset: string; file: string }> },
): Promise<Response> {
  const { asset, file } = await params;
  const m = /^([a-z-]+)\.(png|webp|avif)$/.exec(file);
  if (!ASSET_ID_RE.test(asset) || !m || !Object.hasOwn(SIZES, m[1])) {
    return notFound();
  }
  const src = await fetchIllustration(asset);
  if (!src) return notFound();
  const format = m[2] as Format;
  const body = await illustrationVariant(src, m[1], format);
  return new Response(new Uint8Array(body), {
    headers: {
      "Content-Type": TYPES[format],
      "Content-Length": String(body.length),
      // Asset ids are content hashes: a new image gets a new URL.
      "Cache-Control": "public, max-age=86400, s-maxage=86400",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
