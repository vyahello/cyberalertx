"""The production nginx config, run for real: one Referrer-Policy per response (O87).

The repo's `server/nginx/cyberalertx.conf` is loaded by an unprivileged nginx
in a temporary prefix. Only the parts that need root or the live machine are
rewritten: TLS off, high loopback ports, the access log in the prefix, and
both upstreams pointed at a fake that answers like Next.js and the API. Every
header directive, the `map` and `proxy_hide_header` run exactly as written.

Skipped where no nginx binary is installed.
"""
from __future__ import annotations

import http.server
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

CONF = Path(__file__).resolve().parents[1] / "server" / "nginx" / "cyberalertx.conf"
NGINX = shutil.which("nginx") or ("/usr/sbin/nginx" if Path("/usr/sbin/nginx").exists() else None)

pytestmark = pytest.mark.skipif(NGINX is None, reason="nginx is not installed")

GO_DESTINATIONS = {
    "/go/telegram?ed=en&from=header": "https://t.me/cyberalertx_en",
    "/go/telegram?ed=ua&from=menu": "https://t.me/cyberalertx_ua",
    "/go/threads?ed=en&from=footer": "https://www.threads.com/@cyberalertx",
    "/go/threads?ed=ua&from=homepage": "https://www.threads.com/@cyberalertx_ua",
}
SECURITY_HEADERS = ("x-frame-options", "x-content-type-options", "permissions-policy",
                    "strict-transport-security", "content-security-policy-report-only", "accept-ch")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _Upstream(http.server.BaseHTTPRequestHandler):
    """Answers like the app: /go/* the way app/go/[platform]/route.ts does
    (including its own Referrer-Policy), /leaky sets a different policy, the
    rest is a plain page or API answer without one."""

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        path = self.path.split("?")[0]
        if path.startswith("/go/"):
            self.send_response(302)
            self.send_header("Location", GO_DESTINATIONS.get(self.path, "https://t.me/cyberalertx_en"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("Referrer-Policy", "no-referrer")
        elif path == "/leaky":
            self.send_response(200)
            self.send_header("Referrer-Policy", "unsafe-url")
        else:
            self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b"ok")

    do_HEAD = do_GET  # noqa: N815 - http.server API

    def log_message(self, *args: object) -> None:
        pass


def _test_config(prefix: Path, port: int, upstream: int) -> str:
    text = CONF.read_text(encoding="utf-8")
    text = text.replace("listen 80;", f"listen 127.0.0.1:{_free_port()};")
    text = re.sub(r"listen 443 ssl[^;]*;", f"listen 127.0.0.1:{port};", text)
    text = re.sub(r"^\s*ssl_certificate(_key)?\s[^;]*;\s*$", "", text, flags=re.M)
    text = re.sub(r"access_log\s+\S+\s+cax_json;", f"access_log {prefix}/access.log cax_json;", text)
    text = re.sub(r"proxy_pass http://127\.0\.0\.1:(3000|8000);", f"proxy_pass http://127.0.0.1:{upstream};", text)
    assert "ssl_certificate" not in text
    assert not re.search(r"proxy_pass http://127\.0\.0\.1:(3000|8000);", text)
    return f"""
pid {prefix}/nginx.pid;
error_log {prefix}/error.log;
events {{ worker_connections 64; }}
http {{
    access_log off;
    client_body_temp_path {prefix}/tmp; proxy_temp_path {prefix}/tmp;
    fastcgi_temp_path {prefix}/tmp; uwsgi_temp_path {prefix}/tmp; scgi_temp_path {prefix}/tmp;
    log_format cax_json '$remote_addr $request';
    {text}
}}
"""


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    prefix = tmp_path_factory.mktemp("nginx")
    (prefix / "tmp").mkdir()
    up = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    port = _free_port()
    conf = prefix / "nginx.conf"
    conf.write_text(_test_config(prefix, port, up.server_address[1]), encoding="utf-8")
    assert NGINX is not None
    check = subprocess.run([NGINX, "-t", "-p", str(prefix), "-c", str(conf)], capture_output=True, text=True)
    if check.returncode != 0:
        pytest.fail(f"nginx -t failed: {check.stderr[-800:]}")
    proc = subprocess.Popen([NGINX, "-p", str(prefix), "-c", str(conf), "-g", "daemon off;"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        up.shutdown()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def _get(url: str, method: str = "GET", host: str = "cyberalertx.com") -> tuple[int, list[tuple[str, str]]]:
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, method=method, headers={"Host": host})
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, [(k.lower(), v) for k, v in resp.headers.items()]
    except urllib.error.HTTPError as exc:
        return exc.code, [(k.lower(), v) for k, v in exc.headers.items()]


def _values(headers: list[tuple[str, str]], name: str) -> list[str]:
    return [v for k, v in headers if k == name]


@pytest.mark.parametrize("path", sorted(GO_DESTINATIONS))
def test_go_redirect_has_exactly_one_no_referrer_policy(site: str, path: str) -> None:
    for method in ("GET", "HEAD"):
        status, headers = _get(site + path, method)
        assert status == 302
        assert _values(headers, "referrer-policy") == ["no-referrer"]
        assert _values(headers, "location") == [GO_DESTINATIONS[path]]
        assert _values(headers, "cache-control") == ["no-store"]
        assert _values(headers, "x-robots-tag") == ["noindex, nofollow"]


def test_go_keeps_every_other_security_header(site: str) -> None:
    _, headers = _get(site + "/go/telegram?ed=en&from=header")
    for name in SECURITY_HEADERS:
        assert len(_values(headers, name)) == 1, name


@pytest.mark.parametrize("path", ["/en", "/ua/threat/0123456789abcdef", "/sitemap.xml", "/posts/abc", "/goals", "/en/go/x"])
def test_other_paths_keep_the_site_policy_once(site: str, path: str) -> None:
    _, headers = _get(site + path)
    assert _values(headers, "referrer-policy") == ["strict-origin-when-cross-origin"]
    for name in SECURITY_HEADERS:
        assert len(_values(headers, name)) == 1, name


@pytest.mark.parametrize("path", ["/admin", "/admin/", "/admin/review?status=pending", "/admin/search?q=citrix"])
def test_admin_sends_no_referrer(site: str, path: str) -> None:
    """O106: the API sets no-referrer on /admin, but nginx hides upstream
    policies and used to send the site-wide one in its place."""
    _, headers = _get(site + path)
    assert _values(headers, "referrer-policy") == ["no-referrer"]
    for name in SECURITY_HEADERS:
        assert len(_values(headers, name)) == 1, name


@pytest.mark.parametrize("path", ["/administrator", "/en/admin"])
def test_lookalike_paths_keep_the_site_policy(site: str, path: str) -> None:
    _, headers = _get(site + path)
    assert _values(headers, "referrer-policy") == ["strict-origin-when-cross-origin"]


def test_an_upstream_policy_never_adds_a_second_header(site: str) -> None:
    _, headers = _get(site + "/leaky")
    assert _values(headers, "referrer-policy") == ["strict-origin-when-cross-origin"]


@pytest.mark.parametrize("path", ["/", "/en", "/ua/threat/0123456789abcdef?utm_source=x", "/sitemap.xml",
                                  "/go/telegram?ed=en&from=header"])
def test_www_redirects_permanently_to_the_bare_domain(site: str, path: str) -> None:
    for method in ("GET", "HEAD"):
        status, headers = _get(site + path, method, host="www.cyberalertx.com")
        assert status == 301
        assert _values(headers, "location") == ["https://cyberalertx.com" + path]


def test_the_bare_domain_is_not_redirected(site: str) -> None:
    status, _ = _get(site + "/en")
    assert status == 200
