/**
 * GET /media/{asset_id}/{variant}.{png|webp|avif}
 *
 * Public, stable URL for an editorial illustration's platform variants. Every
 * variant is cut from the one stored source with an attention-based crop —
 * never stretched — so OG, Telegram and Threads share the same artwork.
 */
import sharp from "sharp";
import { ASSET_ID_RE, fetchIllustration } from "@/lib/media/illustration";

export const runtime = "nodejs";
// Short enough that a withdrawn illustration (status no longer validated)
// stops being served within the hour; the bytes themselves never change.
export const revalidate = 3600;

const SIZES: Record<string, { width: number; height: number }> = {
  article: { width: 1600, height: 900 },
  og: { width: 1200, height: 630 },
  telegram: { width: 1200, height: 675 },
  "threads-portrait": { width: 1080, height: 1350 },
  "threads-square": { width: 1080, height: 1080 },
  preview: { width: 640, height: 360 },
};
const TYPES = { png: "image/png", webp: "image/webp", avif: "image/avif" } as const;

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
  const { width, height } = SIZES[m[1]];
  const format = m[2] as keyof typeof TYPES;
  // Thumbnails show a 16:9 region around the subject so it stays legible at
  // feed size; larger variants use the whole frame. Editorial (V4) images
  // name that region themselves (an invisible <rect id="cax-focus">) or are
  // composed to be read whole; older images keep the central 62% crop.
  let base = sharp(src);
  const head = src.subarray(0, 200).toString("utf8");
  const editorial = head.startsWith("<svg") && head.includes('id="cax-editorial-4"');
  if (m[1] === "preview" && editorial) {
    const f = /<rect id="cax-focus" x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"/.exec(
      src.subarray(Math.max(0, src.length - 400)).toString("utf8"),
    );
    if (f) {
      const [left, top, width, height] = f.slice(1).map(Number);
      if (width >= 480 && left + width <= 1600 && top + height <= 900) {
        base = sharp(await sharp(src).extract({ left, top, width, height }).png().toBuffer());
      }
    }
  } else if (m[1] === "preview") {
    const meta = await sharp(src).metadata();
    const w = meta.width ?? 0, h = meta.height ?? 0;
    if (w >= 1024 && h >= 576) {
      const cw = Math.round(w * 0.62), ch = Math.round((cw * 9) / 16);
      const left = Math.round((w - cw) / 2), top = Math.max(0, Math.round((h - ch) / 2 - h * 0.04));
      base = sharp(await sharp(src).extract({ left, top, width: cw, height: Math.min(ch, h - top) }).png().toBuffer());
    }
  }
  const pipeline = base.resize({ width, height, fit: "cover", position: sharp.strategy.attention });
  const body =
    format === "png"
      ? await pipeline.png().toBuffer()
      : format === "webp"
        ? await pipeline.webp({ quality: 86 }).toBuffer()
        : await pipeline.avif({ quality: 58 }).toBuffer();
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
