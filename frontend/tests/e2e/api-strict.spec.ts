import http from "node:http";
import type { AddressInfo } from "node:net";
import { expect, test } from "@playwright/test";

/**
 * The API helpers against a local mock API: the strict helpers return only
 * real answers (a list, possibly empty; a post; null for a genuine 404) and
 * throw ApiUnavailableError for timeouts, network failures, server errors
 * and malformed bodies. The graceful helpers keep their fallbacks. No
 * browser, no network beyond 127.0.0.1.
 */

type Mode = "list" | "empty" | "slow" | "error500" | "reset" | "notfound" | "post" | "garbage" | "noitems";
let mode: Mode = "list";
let server: http.Server;
let api: typeof import("../../lib/api");
// Workers are reused across spec files: whatever this spec changes in the
// process (API_URL, the lib/api module loaded with the mock's address) is put
// back in afterAll, so a later spec in the same worker (smoke's /healthz) never
// reaches this spec's closed mock port.
let savedApiUrl: string | undefined;
let hadApiUrl = false;

const POST = { id: "0123456789abcdef", translations: {} };

test.describe.configure({ mode: "serial" });

test.beforeAll(async ({}, info) => {
  test.skip(info.project.name !== "chromium", "node-level checks run once");
  server = http.createServer((req, res) => {
    const json = (status: number, body: unknown) => {
      res.writeHead(status, { "content-type": "application/json" });
      res.end(typeof body === "string" ? body : JSON.stringify(body));
    };
    if (mode === "slow") return void setTimeout(() => json(200, { items: [POST], total: 1 }), 1500);
    if (mode === "reset") return void req.socket.destroy();
    if (mode === "error500") return json(500, { detail: "boom" });
    if (mode === "notfound") return json(404, { detail: "post not found" });
    if (mode === "garbage") return json(200, "<html>not json");
    if (mode === "noitems") return json(200, { results: [] });
    if (mode === "empty") return json(200, { items: [], total: 0 });
    if (req.url?.startsWith("/posts/")) return json(200, POST);
    return json(200, { items: [POST], total: 1 });
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", () => r()));
  hadApiUrl = "API_URL" in process.env;
  savedApiUrl = process.env.API_URL;
  process.env.API_URL = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  // Loaded after API_URL is set (the module reads it once). `require` goes
  // through Playwright's TypeScript transform; a native import() would not.
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  api = require("../../lib/api") as typeof import("../../lib/api");
});

test.afterAll(async () => {
  await new Promise<void>((r) => (server ? server.close(() => r()) : r()));
  if (!api) return; // skipped project: nothing was changed
  if (hadApiUrl) process.env.API_URL = savedApiUrl;
  else delete process.env.API_URL;
  delete require.cache[require.resolve("../../lib/api")];
});

const strictError = async (p: Promise<unknown>) => {
  const err = await p.then(
    () => null,
    (e: unknown) => e,
  );
  expect(err, "the strict helper must throw").toBeInstanceOf(api.ApiUnavailableError);
  return err as InstanceType<typeof api.ApiUnavailableError>;
};

test("a genuine empty list is returned as an empty list", async () => {
  mode = "empty";
  expect(await api.fetchPostsStrict("en", 10)).toEqual([]);
  expect(await api.fetchPosts("en", 10)).toEqual([]);
});

test("a normal list and a post come back as they are", async () => {
  mode = "list";
  expect((await api.fetchPostsStrict("ua", 10)).map((p) => p.id)).toEqual([POST.id]);
  expect((await api.fetchPostStrict(POST.id))?.id).toBe(POST.id);
});

test("a timeout throws (kind timeout); the graceful helper still returns []", async () => {
  mode = "slow";
  const e = await strictError(api.fetchPostsStrict("en", 10, { timeoutMs: 300 }));
  expect(e.kind).toBe("timeout");
  expect(await api.fetchPosts("en", 10, { timeoutMs: 300 })).toEqual([]);
  expect((await strictError(api.fetchPostStrict(POST.id, { timeoutMs: 300 }))).kind).toBe("timeout");
});

test("a network failure throws (kind network)", async () => {
  mode = "reset";
  expect((await strictError(api.fetchPostsStrict("en", 10))).kind).toBe("network");
  expect((await strictError(api.fetchPostStrict(POST.id))).kind).toBe("network");
  expect(await api.fetchPost(POST.id)).toBeNull();
});

test("a server error throws (kind status, 500), never an empty list or null", async () => {
  mode = "error500";
  const list = await strictError(api.fetchPostsStrict("ua", 10));
  expect([list.kind, list.status]).toEqual(["status", 500]);
  const one = await strictError(api.fetchPostStrict(POST.id));
  expect([one.kind, one.status]).toEqual(["status", 500]);
});

test("a genuine 404 on a post is null; a 404 on the list is a failure", async () => {
  mode = "notfound";
  expect(await api.fetchPostStrict("0000000000000000")).toBeNull();
  const list = await strictError(api.fetchPostsStrict("en", 10));
  expect([list.kind, list.status]).toEqual(["status", 404]);
});

test("a malformed body throws (kind malformed)", async () => {
  mode = "garbage";
  expect((await strictError(api.fetchPostsStrict("en", 10))).kind).toBe("malformed");
  expect((await strictError(api.fetchPostStrict(POST.id))).kind).toBe("malformed");
  mode = "noitems";
  expect((await strictError(api.fetchPostsStrict("en", 10))).kind).toBe("malformed");
});
