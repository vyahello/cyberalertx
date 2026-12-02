"""Reading `/seo/inventory` over HTTP (cyberalertx/seo/inventory_client.py, O86).

A complete inventory or a named failure, never a partial list. Transport
cases run against a real socket server, so h11/httpx see the actual broken
transfer; the rest use httpx's mock transport.
"""
from __future__ import annotations

import json
import socket
import threading
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest

from cyberalertx.seo.inventory_client import InventoryFetchError, fetch_inventory

BASE = "http://api.test"


def _entry(n: int) -> dict[str, Any]:
    fp = f"{n:016x}"
    return {"id": fp, "locales": ["en"], "paths": {"en": f"/en/threat/{fp}"},
            "published_at": "2026-12-01T00:00:00Z", "lastmod": "2026-12-01T00:00:00Z"}


def _inventory_app(n: int = 5, *, complete: bool = True, snapshot: Callable[[int], str] = lambda call: "s1",
                   mutate: Callable[[dict[str, Any], int], None] | None = None) -> httpx.MockTransport:
    entries = [_entry(i) for i in range(n)]
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        q = req.url.params
        cursor, limit = int(q.get("cursor", 0)), int(q.get("limit", 500))
        snap = snapshot(calls["n"])
        if q.get("snapshot") not in (None, snap):
            return httpx.Response(409, json={"error": "snapshot changed", "snapshot": snap})
        page = entries[cursor:cursor + limit]
        body: dict[str, Any] = {"items": page, "total": n, "cursor": cursor,
                                "next_cursor": cursor + limit if cursor + limit < n else None,
                                "snapshot": snap, "complete": complete, "per_locale": {"en": n}}
        if mutate:
            mutate(body, calls["n"])
        return httpx.Response(200, json=body)
    return httpx.MockTransport(handler)


def _fetch(transport: httpx.BaseTransport, **kw: Any) -> Any:
    with httpx.Client(transport=transport, timeout=2.0) as http:
        return fetch_inventory(BASE, http=http, **kw)


def _reason(transport: httpx.BaseTransport, **kw: Any) -> InventoryFetchError:
    with pytest.raises(InventoryFetchError) as info:
        _fetch(transport, **kw)
    return info.value


def test_complete_inventory_across_pages() -> None:
    inv = _fetch(_inventory_app(5), page_size=2)
    assert inv.total == 5 and len(inv.items) == 5 and inv.snapshot == "s1"
    assert inv.paths() == {f"/en/threat/{i:016x}" for i in range(5)}


def test_inventory_changing_between_pages_is_refused() -> None:
    err = _reason(_inventory_app(5, snapshot=lambda call: "s1" if call == 1 else "s2"), page_size=2)
    assert err.reason == "snapshot_changed" and err.temporary


def test_missing_page_is_incomplete_pagination() -> None:
    def skip(body: dict[str, Any], call: int) -> None:
        if call == 1:
            body["next_cursor"] = 4           # jumps over entries 2-3
    assert _reason(_inventory_app(5, mutate=skip), page_size=2).reason == "incomplete_pagination"


def test_last_page_missing_is_incomplete_pagination() -> None:
    def stop(body: dict[str, Any], call: int) -> None:
        if call == 2:
            body["next_cursor"] = None        # claims to be the end after 4 of 5
    assert _reason(_inventory_app(5, mutate=stop), page_size=2).reason == "incomplete_pagination"


def test_total_changing_mid_way_is_incomplete_pagination() -> None:
    def grow(body: dict[str, Any], call: int) -> None:
        if call == 2:
            body["total"] = 6
    assert _reason(_inventory_app(5, mutate=grow), page_size=2).reason == "incomplete_pagination"


def test_repeated_entries_are_incomplete_pagination() -> None:
    def repeat(body: dict[str, Any], call: int) -> None:
        if call == 2:
            body["items"] = [_entry(0), _entry(1)]
    assert _reason(_inventory_app(4, mutate=repeat), page_size=2).reason == "incomplete_pagination"


def test_partial_inventory_is_refused() -> None:
    err = _reason(_inventory_app(5, complete=False))
    assert err.reason == "incomplete_inventory" and not err.temporary


def test_empty_inventory_is_refused() -> None:
    assert _reason(_inventory_app(0)).reason == "empty"


def test_invalid_json_is_not_a_transport_failure() -> None:
    t = httpx.MockTransport(lambda req: httpx.Response(200, content=b"<html>proxy error</html>"))
    err = _reason(t)
    assert err.reason == "invalid_json" and not err.temporary


def test_json_cut_mid_document_is_truncated() -> None:
    whole = json.dumps({"items": [_entry(0)], "total": 1, "snapshot": "s1", "complete": True,
                        "next_cursor": None}).encode()
    t = httpx.MockTransport(lambda req: httpx.Response(200, content=whole[: len(whole) // 2]))
    err = _reason(t)
    assert err.reason == "truncated_json" and err.temporary


def test_wrong_shape_is_refused() -> None:
    t = httpx.MockTransport(lambda req: httpx.Response(200, json={"items": "nope"}))
    assert _reason(t).reason == "invalid_shape"


def test_error_status_and_timeout_and_unreachable() -> None:
    assert _reason(httpx.MockTransport(lambda req: httpx.Response(503))).reason == "http_error"

    def slow(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)
    assert _reason(httpx.MockTransport(slow)).reason == "timeout"

    def refused(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)
    assert _reason(httpx.MockTransport(refused)).reason == "unreachable"


# ------------------------------------------------------------------ real sockets


@pytest.fixture
def raw_server() -> Iterator[Callable[[Callable[[socket.socket], None]], str]]:
    servers: list[socket.socket] = []

    def start(behaviour: Callable[[socket.socket], None]) -> str:
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(4)
        servers.append(srv)

        def serve() -> None:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            with conn:
                conn.recv(65536)
                behaviour(conn)
        threading.Thread(target=serve, daemon=True).start()
        return f"http://127.0.0.1:{srv.getsockname()[1]}"
    yield start
    for s in servers:
        s.close()


BODY = json.dumps({"items": [_entry(i) for i in range(50)], "total": 50, "snapshot": "s1",
                   "complete": True, "next_cursor": None, "cursor": 0}).encode()


def _real(url: str) -> InventoryFetchError:
    with httpx.Client(timeout=2.0) as http, pytest.raises(InventoryFetchError) as info:
        fetch_inventory(url, http=http)
    return info.value


def test_real_transfer_cut_before_content_length(raw_server: Any) -> None:
    def cut(conn: socket.socket) -> None:
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                     + f"Content-Length: {len(BODY)}\r\n\r\n".encode() + BODY[:300])
    err = _real(raw_server(cut))
    assert err.reason == "transfer_interrupted" and err.temporary


def test_real_connection_reset_during_transfer(raw_server: Any) -> None:
    def reset(conn: socket.socket) -> None:
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n"
                     + f"{300:x}\r\n".encode() + BODY[:300] + b"\r\n")
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
    err = _real(raw_server(reset))
    assert err.reason == "transfer_interrupted" and err.temporary


def test_real_server_that_never_answers_times_out(raw_server: Any) -> None:
    stop = threading.Event()
    url = raw_server(lambda conn: stop.wait(5))
    try:
        assert _real(url).reason == "timeout"
    finally:
        stop.set()


def test_real_complete_answer(raw_server: Any) -> None:
    def ok(conn: socket.socket) -> None:
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                     + f"Content-Length: {len(BODY)}\r\nConnection: close\r\n\r\n".encode() + BODY)
    with httpx.Client(timeout=2.0) as http:
        inv = fetch_inventory(raw_server(ok), http=http)
    assert inv.total == 50 and len(inv.paths()) == 50
