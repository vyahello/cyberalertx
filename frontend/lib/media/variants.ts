/**
 * Finished sizes of an illustration: drawn once, then served from disk.
 *
 * Drawing one size costs 0.4 to 1 s of processor time (the source is a large
 * SVG). The CDN keeps a copy for a day at each of its locations, so a page
 * whose ~40 thumbnails had all expired used to draw them all at once on a
 * two-core server: images took 15 to 30 s and pages waited behind them (O111).
 *
 *  - The result is kept on disk, named by the hash of the source bytes, so a
 *    changed image never meets an old file. The directory survives releases,
 *    is not part of the backup, and may be deleted at any time.
 *  - At most two are drawn at a time; the rest wait, and pages stay fast.
 *  - The same size asked for twice at once is drawn once.
 */
import { createHash, randomUUID } from "node:crypto";
import { mkdir, readFile, rename, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import sharp from "sharp";

export const SIZES: Record<string, { width: number; height: number }> = {
  article: { width: 1600, height: 900 },
  og: { width: 1200, height: 630 },
  telegram: { width: 1200, height: 675 },
  "threads-portrait": { width: 1080, height: 1350 },
  "threads-square": { width: 1080, height: 1080 },
  preview: { width: 640, height: 360 },
};
export const TYPES = { png: "image/png", webp: "image/webp", avif: "image/avif" } as const;
export type Format = keyof typeof TYPES;

/** Change this when a size, the crop or an encoder setting changes. */
const RECIPE = "r1";
export const MAX_RENDERS = 2;
/** Large PNGs (social networks fetch them once) are not worth the space. */
const MAX_KEPT_BYTES = 400 * 1024;

function cacheDir(): string | null {
  const set = process.env.MEDIA_CACHE_DIR;
  if (set === "off") return null;
  return set || path.join(process.env.XDG_CACHE_HOME || path.join(os.homedir(), ".cache"), "cyberalertx", "media");
}

// ---------------------------------------------------------------- at most MAX_RENDERS at a time

let active = 0;
const waiting: (() => void)[] = [];

export async function limited<T>(work: () => Promise<T>): Promise<T> {
  if (active >= MAX_RENDERS) await new Promise<void>((go) => waiting.push(go));
  else active += 1;
  try {
    return await work();
  } finally {
    const next = waiting.shift();
    if (next) next(); // the slot passes on, so `active` stays the same
    else active -= 1;
  }
}

// ---------------------------------------------------------------- drawing

type Region = { left: number; top: number; width: number; height: number };

/**
 * Thumbnails show a 16:9 region around the subject so it stays legible at feed
 * size; larger sizes use the whole frame. Editorial (V4) images name that
 * region themselves (an invisible <rect id="cax-focus">) or are composed to be
 * read whole; older images keep the central 62% crop.
 */
async function thumbnailRegion(src: Buffer): Promise<Region | null> {
  const head = src.subarray(0, 200).toString("utf8");
  if (head.startsWith("<svg") && head.includes('id="cax-editorial-4"')) {
    const f = /<rect id="cax-focus" x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"/.exec(
      src.subarray(Math.max(0, src.length - 400)).toString("utf8"),
    );
    if (!f) return null;
    const [left, top, width, height] = f.slice(1).map(Number);
    return width >= 480 && left + width <= 1600 && top + height <= 900 ? { left, top, width, height } : null;
  }
  const { width: w = 0, height: h = 0 } = await sharp(src).metadata();
  if (w < 1024 || h < 576) return null;
  const width = Math.round(w * 0.62);
  const left = Math.round((w - width) / 2);
  const cut = Math.round((width * 9) / 16);
  const top = Math.max(0, Math.round((h - cut) / 2 - h * 0.04));
  return { left, top, width, height: Math.min(cut, h - top) };
}

async function draw(src: Buffer, variant: string, format: Format): Promise<Buffer> {
  const { width, height } = SIZES[variant];
  const region = variant === "preview" ? await thumbnailRegion(src) : null;
  const base = region ? sharp(src).extract(region) : sharp(src);
  const out = base.resize({ width, height, fit: "cover", position: sharp.strategy.attention });
  if (format === "png") return out.png().toBuffer();
  if (format === "webp") return out.webp({ quality: 86 }).toBuffer();
  // Effort 2 instead of the default 4: a fifth of the time, about 5% more bytes, no visible
  // difference (PSNR above 41 dB on six stored images).
  return out.avif({ quality: 58, effort: 2 }).toBuffer();
}

// ---------------------------------------------------------------- the kept copy

const drawing = new Map<string, Promise<Buffer>>();
let warned = false;

async function keep(file: string, body: Buffer): Promise<void> {
  const tmp = `${file}.${randomUUID()}.tmp`;
  try {
    await mkdir(path.dirname(file), { recursive: true });
    await writeFile(tmp, body);
    await rename(tmp, file); // a reader sees the whole file or none
  } catch (err) {
    await rm(tmp, { force: true }).catch(() => undefined);
    if (!warned) console.error("media: finished images cannot be kept on disk:", err);
    warned = true;
  }
}

/** The requested size of `src`, from disk when it was drawn before. */
export async function illustrationVariant(src: Buffer, variant: string, format: Format): Promise<Buffer> {
  const dir = cacheDir();
  const hash = createHash("sha256").update(src).digest("hex").slice(0, 32);
  const name = `${hash}.${variant}.${RECIPE}.${format}`;
  const file = dir && path.join(dir, hash.slice(0, 2), name);
  if (file) {
    const kept = await readFile(file).catch(() => null);
    if (kept?.length) return kept;
  }
  const running = drawing.get(name);
  if (running) return running;
  const work = limited(() => draw(src, variant, format)).then(async (body) => {
    if (file && body.length <= MAX_KEPT_BYTES) await keep(file, body);
    return body;
  });
  drawing.set(name, work);
  try {
    return await work;
  } finally {
    drawing.delete(name);
  }
}
