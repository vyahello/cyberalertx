/**
 * /favicon.ico (public/favicon.ico). Browsers and crawlers ask for it even
 * when the page declares its icons; Googlebot got a 404 for it (Dec 2026).
 * It holds the two declared brand PNGs unchanged (32x32 and 180x180, ICO
 * entries with PNG payloads), so it cannot drift from the brand icons: if
 * one of them changes, rebuild the ICO from them.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

const PUBLIC = join(__dirname, "..", "..", "public");

test("favicon.ico holds exactly the declared brand PNGs", () => {
  const ico = readFileSync(join(PUBLIC, "favicon.ico"));
  expect(ico.readUInt16LE(0)).toBe(0); // reserved
  expect(ico.readUInt16LE(2)).toBe(1); // type: icon
  const count = ico.readUInt16LE(4);
  const expected = [
    { size: 32, file: "brand/favicon-32.png" },
    { size: 180, file: "brand/apple-touch-icon.png" },
  ];
  expect(count).toBe(expected.length);
  let end = 6 + 16 * count;
  expected.forEach(({ size, file }, i) => {
    const e = 6 + 16 * i;
    expect(ico.readUInt8(e)).toBe(size % 256);
    expect(ico.readUInt8(e + 1)).toBe(size % 256);
    const length = ico.readUInt32LE(e + 8);
    const offset = ico.readUInt32LE(e + 12);
    expect(offset).toBe(end);
    expect(ico.subarray(offset, offset + length).equals(readFileSync(join(PUBLIC, file)))).toBe(true);
    end = offset + length;
  });
  expect(ico.length).toBe(end);
});
