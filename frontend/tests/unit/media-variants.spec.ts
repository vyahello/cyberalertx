/** O111: a finished image size is drawn once, kept on disk, and at most two are drawn at a time. */
import { mkdtemp, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { expect, test } from "@playwright/test";
import sharp from "sharp";
import { MAX_RENDERS, SIZES, illustrationVariant, limited } from "../../lib/media/variants";

const svg = (fill: string, focus = '<rect id="cax-focus" x="800" y="0" width="800" height="450" fill="none"/>') =>
  Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" id="cax-editorial-4" width="1600" height="900" viewBox="0 0 1600 900">` +
      `<rect width="800" height="900" fill="#0000ff"/><rect x="800" width="800" height="900" fill="${fill}"/>${focus}</svg>`,
  );

test.describe.configure({ mode: "serial" });
let dir = "";
test.beforeEach(async () => {
  dir = await mkdtemp(path.join(tmpdir(), "cax-media-"));
  process.env.MEDIA_CACHE_DIR = dir;
});
test.afterEach(async () => {
  delete process.env.MEDIA_CACHE_DIR;
  await rm(dir, { recursive: true, force: true });
});
const files = async () => (await readdir(dir, { recursive: true })).filter((f) => f.includes("."));

test("every size and format has the right dimensions", async () => {
  for (const [variant, want] of Object.entries(SIZES)) {
    for (const format of ["png", "webp", "avif"] as const) {
      const meta = await sharp(await illustrationVariant(svg("#ff0000"), variant, format)).metadata();
      expect([meta.width, meta.height], `${variant}.${format}`).toEqual([want.width, want.height]);
    }
  }
});

test("a thumbnail shows the region the image names", async () => {
  const { dominant } = await sharp(await illustrationVariant(svg("#ff0000"), "preview", "png")).stats();
  expect(dominant.r).toBeGreaterThan(200);
  expect(dominant.b).toBeLessThan(60);
});

test("the second request is served from disk", async () => {
  const src = svg("#00ff00");
  const first = await illustrationVariant(src, "preview", "avif");
  const kept = await files();
  expect(kept).toHaveLength(1);
  await writeFile(path.join(dir, kept[0]), "from disk");
  expect((await illustrationVariant(src, "preview", "avif")).toString()).toBe("from disk");
  expect(first.length).toBeGreaterThan(100);
});

test("a changed image never meets an old file", async () => {
  await illustrationVariant(svg("#00ff00"), "preview", "webp");
  await illustrationVariant(svg("#ff00ff"), "preview", "webp");
  expect(await files()).toHaveLength(2);
});

test("the same size asked for many times at once is drawn once", async () => {
  const src = svg("#123456");
  const all = await Promise.all(Array.from({ length: 12 }, () => illustrationVariant(src, "og", "avif")));
  expect(new Set(all).size).toBe(1); // the very same buffer
});

test("an unusable directory still serves the image", async () => {
  const blocked = path.join(dir, "a-file");
  await writeFile(blocked, "x");
  process.env.MEDIA_CACHE_DIR = blocked;
  expect((await illustrationVariant(svg("#abcdef"), "preview", "webp")).length).toBeGreaterThan(100);
  process.env.MEDIA_CACHE_DIR = "off";
  expect((await illustrationVariant(svg("#abcdef"), "preview", "webp")).length).toBeGreaterThan(100);
});

test("no more than two run at a time, and a failure frees its place", async () => {
  let now = 0;
  let most = 0;
  const job = (fail: boolean) => () =>
    limited(async () => {
      now += 1;
      most = Math.max(most, now);
      await new Promise((r) => setTimeout(r, 10));
      now -= 1;
      if (fail) throw new Error("broken");
      return 1;
    }).catch(() => 0);
  const got = await Promise.all(Array.from({ length: 11 }, (_, i) => job(i % 3 === 0)()));
  expect(most).toBe(MAX_RENDERS);
  expect(got.reduce((a: number, b) => a + b, 0)).toBe(7);
});
