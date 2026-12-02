/**
 * /sitemap.xml proxy (lib/sitemapProxy.ts) against real misbehaving upstreams
 * (OPEN_ISSUES O86). Every failure must become a 503 that nobody caches,
 * with Retry-After 300. Only a complete, verified document is served.
 */
import { createHash } from "node:crypto";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { expect, test } from "@playwright/test";
import { loadSitemap, sitemapResponse, type SitemapResult } from "../../lib/sitemapProxy";

const URLS = [
  "https://cyberalertx.com/en",
  "https://cyberalertx.com/en/threat/7818bac7e14a612a",
  "https://cyberalertx.com/ua/threat/7818bac7e14a612a",
];
const XML = Buffer.from(
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n` +
    URLS.map((u) => `<url><loc>${u}</loc><xhtml:link rel="alternate" hreflang="uk" href="${u}"/></url>`).join("\n") +
    `\n</urlset>\n`,
);
const SHA = createHash("sha256").update(XML).digest("hex");

function headers(extra: Record<string, string> = {}): Record<string, string> {
  return {
    "Content-Type": "application/xml",
    "X-Sitemap-Status": "fresh",
    "X-Sitemap-Built": "2026-12-02T15:29:40Z",
    "X-Sitemap-Urls": String(URLS.length),
    "X-Sitemap-Sha256": SHA,
    ...extra,
  };
}

type Handler = (req: http.IncomingMessage, res: http.ServerResponse) => void;

async function withUpstream(handler: Handler, run: (base: string) => Promise<void>): Promise<void> {
  const server = http.createServer(handler);
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  const { port } = server.address() as AddressInfo;
  try {
    await run(`http://127.0.0.1:${port}`);
  } finally {
    server.closeAllConnections();
    await new Promise<void>((r) => server.close(() => r()));
  }
}

async function expectFailure(result: SitemapResult, reason: string): Promise<void> {
  expect(result.ok).toBe(false);
  if (!result.ok) expect(result.reason).toBe(reason);
  const res = sitemapResponse(result);
  expect(res.status).toBe(503);
  expect(res.headers.get("cache-control")).toBe("no-store");
  expect(res.headers.get("retry-after")).toBe("300");
  expect(res.headers.get("x-robots-tag")).toBe("noindex");
  expect(res.headers.get("x-sitemap-error")).toBe(reason);
  const body = await res.text();
  expect(body).not.toContain("<urlset");
}

test("a complete, verified document is served as is", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(200, { ...headers(), "Content-Length": String(XML.length) });
    res.end(XML);
  }, async (base) => {
    const result = await loadSitemap(base);
    expect(result.ok).toBe(true);
    const res = sitemapResponse(result);
    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toBe("application/xml; charset=utf-8");
    expect(res.headers.get("cache-control")).toBe("public, max-age=300");
    expect(res.headers.get("x-sitemap-urls")).toBe("3");
    expect(Buffer.from(await res.arrayBuffer()).equals(XML)).toBe(true);
  });
});

test("a chunked transfer without Content-Length is accepted when it verifies", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(200, headers());
    res.write(XML.subarray(0, 100));
    res.end(XML.subarray(100));
  }, async (base) => {
    expect((await loadSitemap(base)).ok).toBe(true);
  });
});

test("body cut short of its Content-Length: 503", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(200, { ...headers(), "Content-Length": String(XML.length) });
    res.write(XML.subarray(0, Math.floor(XML.length / 2)));
    res.socket?.destroy();
  }, async (base) => {
    const result = await loadSitemap(base);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(["transfer_interrupted", "length_mismatch"]).toContain(result.reason);
    await expectFailure(result, result.ok ? "" : result.reason);
  });
});

test("connection reset during a chunked transfer: 503 transfer_interrupted", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(200, headers());
    res.write(XML.subarray(0, 120));
    setTimeout(() => res.socket?.resetAndDestroy(), 20);
  }, async (base) => {
    await expectFailure(await loadSitemap(base), "transfer_interrupted");
  });
});

test("a body that stops before </urlset> but ends cleanly: 503 truncated", async () => {
  const cut = XML.subarray(0, XML.indexOf("</urlset>"));
  await withUpstream((_req, res) => {
    res.writeHead(200, { ...headers({ "X-Sitemap-Sha256": "" }), "Content-Length": String(cut.length) });
    res.end(cut);
  }, async (base) => {
    await expectFailure(await loadSitemap(base), "truncated");
  });
});

test("an entry missing at a tag boundary: 503 count_mismatch", async () => {
  const short = Buffer.from(XML.toString().replace(/<url><loc>https:\/\/cyberalertx\.com\/en<\/loc>[^\n]*\n/, ""));
  await withUpstream((_req, res) => {
    res.writeHead(200, headers({ "X-Sitemap-Sha256": "" }));
    res.end(short);
  }, async (base) => {
    await expectFailure(await loadSitemap(base), "count_mismatch");
  });
});

test("same length, different bytes: 503 checksum_mismatch", async () => {
  const altered = Buffer.from(XML.toString().replace("7818bac7e14a612a", "7818bac7e14a612b"));
  await withUpstream((_req, res) => {
    res.writeHead(200, headers());
    res.end(altered);
  }, async (base) => {
    await expectFailure(await loadSitemap(base), "checksum_mismatch");
  });
});

test("an empty urlset: 503 count_mismatch", async () => {
  const empty = Buffer.from('<?xml version="1.0"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n</urlset>\n');
  await withUpstream((_req, res) => {
    res.writeHead(200, headers({ "X-Sitemap-Urls": "0", "X-Sitemap-Sha256": "" }));
    res.end(empty);
  }, async (base) => {
    await expectFailure(await loadSitemap(base), "count_mismatch");
  });
});

test("an HTML error page with 200: 503 not_a_sitemap", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end("<html><body>Bad gateway</body></html>");
  }, async (base) => {
    await expectFailure(await loadSitemap(base), "not_a_sitemap");
  });
});

test("bytes that are not UTF-8: 503 not_a_sitemap", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(200, headers());
    res.end(Buffer.from([0x3c, 0x3f, 0x78, 0x6d, 0x6c, 0xff, 0xfe]));
  }, async (base) => {
    await expectFailure(await loadSitemap(base), "not_a_sitemap");
  });
});

test("the API's own 503 (no valid sitemap yet) keeps its reason", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(503, { "X-Sitemap-Status": "unavailable", "X-Sitemap-Reason": "inventory_failed", "Retry-After": "300" });
    res.end("sitemap temporarily unavailable");
  }, async (base) => {
    const result = await loadSitemap(base);
    await expectFailure(result, "api_unavailable");
    if (!result.ok) expect(result.detail).toBe("inventory_failed");
  });
});

test("any other upstream error status: 503 upstream_error", async () => {
  for (const status of [500, 502, 404]) {
    await withUpstream((_req, res) => {
      res.writeHead(status);
      res.end("x");
    }, async (base) => {
      await expectFailure(await loadSitemap(base), "upstream_error");
    });
  }
});

test("no answer in time: 503 upstream_timeout", async () => {
  await withUpstream(() => {
    /* never answers */
  }, async (base) => {
    await expectFailure(await loadSitemap(base, { timeoutMs: 300 }), "upstream_timeout");
  });
});

test("headers arrive, then the body stalls: 503 upstream_timeout", async () => {
  await withUpstream((_req, res) => {
    res.writeHead(200, headers());
    res.write(XML.subarray(0, 50));
  }, async (base) => {
    await expectFailure(await loadSitemap(base, { timeoutMs: 300 }), "upstream_timeout");
  });
});

test("nothing listening: 503 upstream_unreachable", async () => {
  const server = http.createServer();
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  const { port } = server.address() as AddressInfo;
  await new Promise<void>((r) => server.close(() => r()));
  await expectFailure(await loadSitemap(`http://127.0.0.1:${port}`), "upstream_unreachable");
});
