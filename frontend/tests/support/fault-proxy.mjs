// Fault-injection proxy for staging resilience tests (never used in
// production). Sits between a Next.js server (API_URL) and the API:
//
//   node tests/support/fault-proxy.mjs <listen-port> <api-port>
//
// Passes every request through until a fault is armed for a path pattern:
//
//   GET /__fault?mode=<mode>&match=<regex>   arm (match is tested on path+query)
//   GET /__fault?mode=pass                    disarm
//   GET /__fault                              current state and hit counts
//
// Modes: timeout (hold the request open, answer nothing), reset (destroy the
// connection), error500 (HTTP 500), empty (a genuine, well-formed empty list:
// {"items": [], "total": 0}).
import http from "node:http";

const [listen, apiPort] = process.argv.slice(2).map(Number);
let fault = { mode: "pass", match: null };
const hits = { pass: 0, timeout: 0, reset: 0, error500: 0, empty: 0 };
const held = new Set();

http
  .createServer((req, res) => {
    const url = new URL(req.url, "http://x");
    if (url.pathname === "/__fault") {
      const mode = url.searchParams.get("mode");
      if (mode) {
        fault = { mode, match: mode === "pass" ? null : new RegExp(url.searchParams.get("match") || ".") };
        if (mode === "pass") for (const r of held) r.destroy();
      }
      res.writeHead(200, { "content-type": "application/json" });
      return res.end(JSON.stringify({ mode: fault.mode, match: fault.match && String(fault.match), hits }));
    }
    const target = req.url;
    const active = fault.mode !== "pass" && fault.match.test(target);
    if (active) {
      hits[fault.mode] = (hits[fault.mode] ?? 0) + 1;
      if (fault.mode === "timeout") {
        held.add(req.socket);
        req.socket.on("close", () => held.delete(req.socket));
        return; // never answer; the client's own timeout fires
      }
      if (fault.mode === "reset") return req.socket.destroy();
      if (fault.mode === "error500") {
        res.writeHead(500, { "content-type": "application/json" });
        return res.end('{"detail":"injected server error"}');
      }
      if (fault.mode === "empty") {
        res.writeHead(200, { "content-type": "application/json" });
        return res.end('{"items":[],"total":0}');
      }
    }
    hits.pass++;
    const up = http.request({ host: "127.0.0.1", port: apiPort, method: req.method, path: target, headers: req.headers }, (ur) => {
      res.writeHead(ur.statusCode, ur.headers);
      ur.pipe(res);
    });
    up.on("error", (e) => {
      res.writeHead(502, { "content-type": "text/plain" });
      res.end(`upstream error: ${e.message}`);
    });
    req.pipe(up);
  })
  .listen(listen, "127.0.0.1", () => console.log(`fault-proxy :${listen} -> api :${apiPort}`));
