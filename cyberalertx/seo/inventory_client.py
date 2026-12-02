"""Read the whole `/seo/inventory` over HTTP, or fail with a reason.

Used by `python -m cyberalertx.tools.sitemap verify` to check the served
sitemap against the API's own inventory. Pages are fetched pinned to the
first page's `snapshot`, so a list stitched from two different inventories
is impossible: the API answers 409 and this raises `snapshot_changed`.

Nothing partial is ever returned. Each failure has a reason, and the
temporary transport failures stay apart from a wrong answer:

  timeout, unreachable, transfer_interrupted, truncated_json  temporary transport
  http_error                       the API answered an error status
  invalid_json, invalid_shape      the API answered something that is not an inventory page
  snapshot_changed                 the inventory changed while paging; retry
  incomplete_pagination            pages missing, overlapping, or not adding up to `total`
  incomplete_inventory             the API itself says its inventory is incomplete
  empty                            the API answered an inventory with no stories

Error texts carry the reason and short facts, never response bodies.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

TEMPORARY = frozenset({"timeout", "unreachable", "transfer_interrupted", "truncated_json", "snapshot_changed"})


class InventoryFetchError(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail

    @property
    def temporary(self) -> bool:
        return self.reason in TEMPORARY


@dataclass
class FetchedInventory:
    items: list[dict[str, Any]]
    snapshot: str
    total: int
    per_locale: dict[str, int] = field(default_factory=dict)

    def paths(self) -> set[str]:
        return {p for i in self.items for p in (i.get("paths") or {}).values()}


def _cut_short(text: str) -> bool:
    """True when `text` is the beginning of a JSON document that stops early:
    it opens like JSON and ends inside a string or with brackets still open."""
    t = text.strip()
    if not t or t[0] not in "{[":
        return False
    depth, in_str, esc = 0, False, False
    for ch in t:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
    return in_str or depth > 0


def _decode(resp: httpx.Response) -> dict[str, Any]:
    declared = resp.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) != len(resp.content):
        raise InventoryFetchError("truncated_json", f"{len(resp.content)} of {declared} bytes")
    text = resp.content.decode("utf-8", errors="replace")
    try:
        body = json.loads(text)
    except json.JSONDecodeError as exc:
        # A document that simply stops is a cut transfer; anything else is not JSON.
        if _cut_short(text):
            raise InventoryFetchError("truncated_json", f"ends at byte {len(resp.content)}") from exc
        raise InventoryFetchError("invalid_json", f"{exc.msg} at {exc.pos}") from exc
    if not isinstance(body, dict):
        raise InventoryFetchError("invalid_shape", "not an object")
    return body


def _page(http: httpx.Client, base_url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        resp = http.get(f"{base_url.rstrip('/')}/seo/inventory", params=params)
    except httpx.TimeoutException as exc:
        raise InventoryFetchError("timeout", type(exc).__name__) from exc
    except httpx.RemoteProtocolError as exc:
        raise InventoryFetchError("transfer_interrupted", type(exc).__name__) from exc
    except (httpx.ReadError, httpx.WriteError) as exc:
        raise InventoryFetchError("transfer_interrupted", type(exc).__name__) from exc
    except httpx.TransportError as exc:
        raise InventoryFetchError("unreachable", type(exc).__name__) from exc
    if resp.status_code == 409:
        raise InventoryFetchError("snapshot_changed", "the inventory changed while paging")
    if resp.status_code != 200:
        raise InventoryFetchError("http_error", f"HTTP {resp.status_code}")
    body = _decode(resp)
    items, total = body.get("items"), body.get("total")
    if not isinstance(items, list) or not isinstance(total, int) or not isinstance(body.get("snapshot"), str):
        raise InventoryFetchError("invalid_shape", "missing items/total/snapshot")
    nxt = body.get("next_cursor")
    if nxt is not None and not isinstance(nxt, int):
        raise InventoryFetchError("invalid_shape", "next_cursor is not an integer")
    return body


def fetch_inventory(base_url: str, *, http: httpx.Client, page_size: int = 2000,
                    locale: str | None = None) -> FetchedInventory:
    """Every inventory entry, from one snapshot, verified to add up."""
    params: dict[str, Any] = {"cursor": 0, "limit": page_size}
    if locale:
        params["locale"] = locale
    first = _page(http, base_url, params)
    snapshot, total = first["snapshot"], first["total"]
    if first.get("complete") is False:
        raise InventoryFetchError("incomplete_inventory", "the API reports an incomplete inventory")
    items: list[dict[str, Any]] = list(first["items"])
    body, cursor = first, 0
    while body.get("next_cursor") is not None:
        expected = cursor + len(body["items"])
        if body["next_cursor"] != expected or not body["items"]:
            raise InventoryFetchError("incomplete_pagination",
                                      f"next_cursor {body['next_cursor']} after {expected} entries")
        cursor = body["next_cursor"]
        body = _page(http, base_url, {**params, "cursor": cursor, "snapshot": snapshot})
        if body["snapshot"] != snapshot:
            raise InventoryFetchError("snapshot_changed", "a page came from another inventory")
        if body["total"] != total:
            raise InventoryFetchError("incomplete_pagination", f"total changed {total} -> {body['total']}")
        items.extend(body["items"])
    if len(items) != total:
        raise InventoryFetchError("incomplete_pagination", f"{len(items)} entries, total says {total}")
    ids = [i.get("id") for i in items]
    if len(set(ids)) != len(ids):
        raise InventoryFetchError("incomplete_pagination", "the same story appears on two pages")
    if total == 0:
        raise InventoryFetchError("empty", "no stories")
    return FetchedInventory(items=items, snapshot=snapshot, total=total,
                            per_locale=dict(first.get("per_locale") or {}))


__all__ = ["FetchedInventory", "InventoryFetchError", "TEMPORARY", "fetch_inventory"]
