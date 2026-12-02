"""Growth Phase 1 / A + B: the archive, the sitemap inventory, the last-known-good
store, and the API answers the article page relies on (404 vs 503).

Everything runs against a real ThreatPostCache in tmp_path and an injected
archive (no Postgres, no network)."""
from __future__ import annotations

import json
import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import pytest
from fastapi.testclient import TestClient

from cyberalertx.ai.cache import ThreatPostCache
from cyberalertx.ai.generator import ContentGenerator
from cyberalertx.ai.rule_based import RuleBasedGenerator
from cyberalertx.api.app import _PostService, build_app
from cyberalertx.models import NewsItem
from cyberalertx.seo.archive import ArchiveSource, ArchiveUnavailable
from cyberalertx.seo.sitemap import (
    Inventory,
    InventoryEntry,
    SitemapError,
    SitemapService,
    SitemapStore,
    build_inventory,
    build_xml,
    locale_post,
    parse_sitemap,
    static_paths,
    validate,
)

BASE = "https://cyberalertx.com"
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def _item(key: str, *, language: str = "en", days_ago: float = 1.0, **kw: Any) -> NewsItem:
    base: dict[str, Any] = dict(
        title=f"Story {key} about a widget flaw",
        source="BleepingComputer",
        url=f"https://e.test/{key}",
        published_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
        raw_content="A widget framework has an RCE flaw.",
        threat_score=60.0,
        category="vulnerability",
        actionability_level="recommended_action",
        actionability_score=0.6,
        source_tier="trusted",
        source_credibility_score=0.8,
        language=language,
    )
    base.update(kw)
    return NewsItem(**base)


def _publish(cache: ThreatPostCache, item: NewsItem, locale: str, **kw: Any) -> None:
    """Cache a render as `generate --use-llm` would (anthropic provenance)."""
    post = RuleBasedGenerator().generate(item, language=locale)
    title = "Критична вразливість у віджеті" if locale == "ua" else "Critical widget flaw"
    fields: dict[str, Any] = {"title": title, "generated_by": "anthropic", **kw}
    cache.set(item.fingerprint, locale, replace(post, **fields))


class _Service(_PostService):
    def __init__(self, live: list[NewsItem], cache: ThreatPostCache) -> None:
        self._items = live
        self._generator = ContentGenerator(provider=None, cache=cache)

    def list_items(self) -> list[NewsItem]:
        return list(self._items)


@pytest.fixture
def world(tmp_path: Path) -> dict[str, Any]:
    cache = ThreatPostCache(tmp_path / "threat_posts.json")
    bilingual = _item("bi", days_ago=1)
    en_only = _item("en", days_ago=2)            # UA translation never rendered
    ua_only = _item("ua", language="ua", days_ago=3, title="Українська новина")
    rule_ua = _item("rb", days_ago=4)             # UA translation is a rule-based placeholder
    held = _item("held", days_ago=5)              # withheld by review in both editions
    unrendered = _item("raw", days_ago=6)         # never rendered at all
    old_bi = _item("oldbi", days_ago=60)          # archive only (left items.json)
    old_ua = _item("oldua", language="ua", days_ago=90, title="Стара новина")
    for loc in ("en", "ua"):
        _publish(cache, bilingual, loc)
        _publish(cache, old_bi, loc)
    _publish(cache, en_only, "en")
    _publish(cache, ua_only, "ua")
    _publish(cache, old_ua, "ua")
    _publish(cache, rule_ua, "en")
    _publish(cache, rule_ua, "ua", generated_by="rule_based")
    for loc in ("en", "ua"):
        _publish(cache, held, loc, review_status="rejected")
    live = [bilingual, en_only, ua_only, rule_ua, held, unrendered]
    archived = [old_bi, old_ua]
    svc = _Service(live, cache)
    svc._archive = ArchiveSource(svc.list_items, enabled=True, pg_all=lambda: live + archived,
                                 pg_get=lambda fp: next((i for i in archived if i.fingerprint == fp), None))
    app = build_app(service=svc, seo_dir=tmp_path / "seo", follow_dir=tmp_path / "metrics")
    return {"client": TestClient(app), "svc": svc, "cache": cache, "app": app, "seo": tmp_path / "seo",
            "items": {i.url.rsplit("/", 1)[1]: i for i in live + archived}}


def fp(world: dict[str, Any], key: str) -> str:
    item: NewsItem = world["items"][key]
    return item.fingerprint


# ------------------------------------------------------------------ inventory


def test_inventory_lists_exactly_the_published_editions(world: dict[str, Any]) -> None:
    body = world["client"].get("/seo/inventory?limit=100").json()
    got = {e["id"]: e["locales"] for e in body["items"]}
    assert got == {
        fp(world, "bi"): ["en", "ua"],
        fp(world, "en"): ["en"],            # no UA page: not listed in UA
        fp(world, "ua"): ["ua"],            # UA-sourced: never an EN URL
        fp(world, "rb"): ["en"],            # rule-based translation is not a page
        fp(world, "oldbi"): ["en", "ua"],   # the archive is covered
        fp(world, "oldua"): ["ua"],
    }
    assert fp(world, "held") not in got and fp(world, "raw") not in got
    assert body["complete"] is True and body["per_locale"] == {"en": 4, "ua": 4}


def test_inventory_paginates_with_a_cursor(world: dict[str, Any]) -> None:
    c = world["client"]
    seen: list[str] = []
    cursor: int | None = 0
    snapshots = set()
    while cursor is not None:
        page = c.get(f"/seo/inventory?limit=2&cursor={cursor}").json()
        assert len(page["items"]) <= 2
        seen += [e["id"] for e in page["items"]]
        snapshots.add(page["snapshot"])
        cursor = page["next_cursor"]
    assert len(seen) == len(set(seen)) == 6 and len(snapshots) == 1
    # newest first, each record carries paths and dates
    first = c.get("/seo/inventory?limit=1").json()["items"][0]
    assert first["id"] == fp(world, "bi") and first["paths"]["ua"] == f"/ua/threat/{first['id']}"
    assert first["lastmod"] >= first["published_at"]
    ua = c.get("/seo/inventory?locale=ua&limit=100").json()
    assert ua["total"] == 4 and all("ua" in e["locales"] for e in ua["items"])


def test_lastmod_uses_the_review_date_when_later(tmp_path: Path) -> None:
    cache = ThreatPostCache(tmp_path / "c.json")
    it = _item("r", days_ago=3)
    reviewed = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    _publish(cache, it, "en", reviewed_at=reviewed)
    inv = build_inventory([it], post_for=lambda i, loc: locale_post(cache, i, loc),
                          dedupe=lambda pool, loc: pool)
    (e,) = inv.entries
    assert e.lastmod > e.published_at and e.lastmod.isoformat()[:10] == reviewed[:10]


def test_future_dated_story_is_not_listed(tmp_path: Path) -> None:
    cache = ThreatPostCache(tmp_path / "c.json")
    it = _item("f", days_ago=-2)
    _publish(cache, it, "en")
    inv = build_inventory([it], post_for=lambda i, loc: locale_post(cache, i, loc), dedupe=lambda p, loc: p)
    assert inv.entries == []


def test_duplicate_coverage_collapses_to_one_story(tmp_path: Path) -> None:
    cache = ThreatPostCache(tmp_path / "c.json")
    a, b = _item("dup1", story_key="s1"), _item("dup2", story_key="s1", source="The Hacker News")
    for it in (a, b):
        _publish(cache, it, "en")
    inv = build_inventory([a, b], post_for=lambda i, loc: locale_post(cache, i, loc),
                          dedupe=lambda pool, loc: pool[:1])
    assert len(inv.entries) == 1 and inv.entries[0].id in {a.fingerprint, b.fingerprint}


# ------------------------------------------------------------------ XML + validation


def _inv(n: int, locales: tuple[str, ...] = ("en", "ua")) -> Inventory:
    entries = [InventoryEntry(id=f"{i:016x}", locales=locales, published_at=NOW - timedelta(hours=i),
                              lastmod=NOW - timedelta(hours=i)) for i in range(n)]
    return Inventory(entries=entries, complete=True)


def test_xml_is_valid_with_hreflang_pairs_and_counts() -> None:
    inv = _inv(3)
    inv.entries.append(InventoryEntry(id="f" * 16, locales=("ua",), published_at=NOW, lastmod=NOW))
    xml = build_xml(inv, base_url=BASE, now=NOW)
    s = validate(xml, inv, base_url=BASE, previous=None, max_drop=0.2)
    assert s.url_count == len(static_paths()) + 7 and s.per_locale == {"en": 3, "ua": 4}
    text = xml.decode()
    assert f'<loc>{BASE}/ua/threat/{"f" * 16}</loc>' in text
    single = text.split(f'<loc>{BASE}/ua/threat/{"f" * 16}</loc>')[1].split("</url>")[0]
    assert "xhtml:link" not in single                         # one edition: no alternates
    assert f'hreflang="uk" href="{BASE}/ua/threat/{0:016x}"' in text
    assert "/en/threat/" + "f" * 16 not in text                # no EN URL for a UA-only story
    assert f"<loc>{BASE}/en/topic/phishing</loc>" in text and f"<loc>{BASE}/ua</loc>" in text


@pytest.mark.parametrize("mutate, reason", [
    (lambda x: x.replace(b"</urlset>", b""), "invalid_xml"),
    (lambda x: x.replace(b"<urlset", b"<sitemapindex", 1).replace(b"</urlset>", b"</sitemapindex>"), "invalid_xml"),
    (lambda x: x.replace(b"</urlset>", b"<url><loc>https://cyberalertx.com/en</loc><lastmod>2026-01-01T00:00:00Z"
                                        b"</lastmod></url></urlset>"), "duplicate_urls"),
    (lambda x: x.replace(b"https://cyberalertx.com/en/threat/0000000000000000</loc>",
                         b"https://evil.test/en/threat/0000000000000000</loc>"), "foreign_url"),
    (lambda x: x.replace(b"<loc>https://cyberalertx.com/en/threat/0000000000000001</loc>",
                         b"<loc>https://cyberalertx.com/en/threat/zz</loc>"), "unknown_url"),
])
def test_validation_rejects_broken_documents(mutate: Callable[[bytes], bytes], reason: str) -> None:
    inv = _inv(3)
    xml = mutate(build_xml(inv, base_url=BASE, now=NOW))
    with pytest.raises(SitemapError) as exc:
        validate(xml, inv, base_url=BASE, previous=None, max_drop=0.2)
    assert exc.value.reason == reason


def test_validation_rejects_dangling_alternate_and_count_mismatch() -> None:
    inv = _inv(2)
    xml = build_xml(inv, base_url=BASE, now=NOW)
    # drop one listed URL but keep its alternates elsewhere
    cut = xml.decode()
    start = cut.index(f"<url><loc>{BASE}/ua/threat/{0:016x}</loc>")
    end = cut.index("</url>", start) + len("</url>")
    broken = (cut[:start] + cut[end:]).encode()
    with pytest.raises(SitemapError) as exc:
        validate(broken, inv, base_url=BASE, previous=None, max_drop=0.2)
    assert exc.value.reason == "dangling_alternate"
    with pytest.raises(SitemapError) as exc:
        validate(build_xml(_inv(1), base_url=BASE, now=NOW), inv, base_url=BASE, previous=None, max_drop=0.2)
    assert exc.value.reason == "count_mismatch"


def test_incomplete_inventory_is_refused() -> None:
    inv = Inventory(entries=[], complete=False, problems=["render cache unreadable"])
    with pytest.raises(SitemapError) as exc:
        validate(build_xml(inv, base_url=BASE, now=NOW), inv, base_url=BASE, previous=None, max_drop=0.2)
    assert exc.value.reason == "incomplete_inventory"


def test_sudden_drop_is_refused_relative_to_the_stored_sitemap() -> None:
    inv = _inv(10)                                   # 20 article URLs
    xml = build_xml(inv, base_url=BASE, now=NOW)
    assert validate(xml, inv, base_url=BASE, previous={"article_urls": 24}, max_drop=0.2)  # -17%: fine
    with pytest.raises(SitemapError) as exc:
        validate(xml, inv, base_url=BASE, previous={"article_urls": 26}, max_drop=0.2)    # -23%
    assert exc.value.reason == "inventory_drop"
    assert validate(xml, inv, base_url=BASE, previous={"article_urls": 26}, max_drop=0.2, allow_drop=True)


# ------------------------------------------------------------------ last known good


class _Inventories:
    """An inventory source that can be switched to fail or shrink."""

    def __init__(self, n: int) -> None:
        self.n = n
        self.fail: Exception | None = None

    def __call__(self) -> Inventory:
        if self.fail:
            raise self.fail
        return _inv(self.n)


def _service(tmp_path: Path, src: _Inventories, clock: list[datetime]) -> SitemapService:
    return SitemapService(SitemapStore(tmp_path / "seo"), src, base_url=BASE, refresh_s=3600,
                          max_drop=0.2, clock=lambda: clock[0])


def test_first_build_happens_in_request_and_is_stored_atomically(tmp_path: Path) -> None:
    clock = [NOW]
    svc = _service(tmp_path, _Inventories(5), clock)
    served = svc.current()
    assert served.status == "rebuilt" and served.xml is not None
    store = svc.store
    assert store.xml_path.read_bytes() == served.xml
    meta = json.loads(store.meta_path.read_text())
    assert meta["article_urls"] == 10 and meta["url_count"] == 10 + len(static_paths())
    leftovers = [p.name for p in store.dir.iterdir() if p.name.startswith(".")]
    assert leftovers == []                         # temp files renamed, none left behind
    assert svc.current().status == "fresh"


def test_failed_rebuild_keeps_serving_last_known_good(tmp_path: Path) -> None:
    clock = [NOW]
    src = _Inventories(5)
    svc = _service(tmp_path, src, clock)
    good = svc.current().xml
    src.fail = ArchiveUnavailable("OperationalError: timeout")   # API / database timeout
    clock[0] = NOW + timedelta(hours=2)
    with pytest.raises(SitemapError) as exc:
        svc.build()
    assert exc.value.reason == "inventory_failed"
    served = svc.current()
    assert served.xml == good and served.status == "stale"
    attempt = svc.store.last_attempt()
    assert attempt and attempt["ok"] is False and attempt["reason"] == "inventory_failed"
    assert "timeout" in attempt["error"]


def test_partial_inventory_never_replaces_the_stored_sitemap(tmp_path: Path) -> None:
    clock = [NOW]
    src = _Inventories(50)
    svc = _service(tmp_path, src, clock)
    good = svc.current().xml
    src.n = 10                                        # half the archive vanished
    with pytest.raises(SitemapError) as exc:
        svc.build()
    assert exc.value.reason == "inventory_drop"
    assert svc.store.xml_path.read_bytes() == good
    svc.build(allow_drop=True)                       # operator accepts the drop
    assert parse_sitemap(svc.store.xml_path.read_bytes(), base_url=BASE).article_urls == 20


def test_no_stored_sitemap_and_failure_gives_503_no_store(world: dict[str, Any]) -> None:
    svc = world["svc"]

    def boom() -> list[NewsItem]:
        raise RuntimeError("connection refused")
    svc._archive = ArchiveSource(svc.list_items, enabled=True, pg_all=boom, pg_get=lambda fp: None)
    r = world["client"].get("/seo/sitemap.xml")
    assert r.status_code == 503
    assert r.headers["cache-control"] == "no-store" and r.headers["retry-after"] == "300"
    assert not (world["seo"] / "sitemap.xml").exists()
    attempt = json.loads((world["seo"] / "last_attempt.json").read_text())
    assert attempt["ok"] is False and attempt["reason"] == "inventory_failed"


def test_corrupt_stored_sitemap_is_not_served(tmp_path: Path) -> None:
    store = SitemapStore(tmp_path / "seo")
    store.save(b"<?xml version='1.0'?><urlset", {"sha256": "x"})
    assert store.load(base_url=BASE) is None


def test_interrupted_save_recovers_a_valid_document(tmp_path: Path) -> None:
    store = SitemapStore(tmp_path / "seo")
    xml = build_xml(_inv(2), base_url=BASE, now=NOW)
    store.save(xml, {"sha256": "stale-meta-from-before"})
    loaded = store.load(base_url=BASE)
    assert loaded is not None and loaded[0] == xml and loaded[1]["recovered"] is True


def test_stale_copy_is_served_while_a_background_build_refreshes(tmp_path: Path) -> None:
    clock = [NOW]
    src = _Inventories(3)
    svc = _service(tmp_path, src, clock)
    svc.current()
    src.n = 4
    clock[0] = NOW + timedelta(hours=2)
    served = svc.current()
    assert served.status == "stale" and parse_sitemap(served.xml or b"", base_url=BASE).article_urls == 6
    assert svc._thread is not None
    svc._thread.join(10)
    assert parse_sitemap(svc.store.xml_path.read_bytes(), base_url=BASE).article_urls == 8


def test_api_serves_the_sitemap_with_status_headers(world: dict[str, Any]) -> None:
    r = world["client"].get("/seo/sitemap.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    assert r.headers["x-sitemap-status"] == "rebuilt" and r.headers["x-sitemap-urls"] == str(10 + 8)
    s = parse_sitemap(r.content, base_url=BASE)
    assert s.per_locale == {"en": 4, "ua": 4}
    assert f"/ua/threat/{fp(world, 'en')}" not in r.text            # EN-only story: no UA URL
    assert f"/en/threat/{fp(world, 'ua')}" not in r.text            # UA-only story: no EN URL
    assert fp(world, "held") not in r.text and fp(world, "raw") not in r.text
    status = world["client"].get("/seo/sitemap/status").json()
    assert status["stored"]["url_count"] == 18 and status["last_attempt"]["ok"] is True


def test_concurrent_builders_serialize_on_the_lock(tmp_path: Path) -> None:
    clock = [NOW]
    svc = _service(tmp_path, _Inventories(5), clock)
    errors: list[BaseException] = []

    def run() -> None:
        try:
            svc.build()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert errors == []
    assert parse_sitemap(svc.store.xml_path.read_bytes(), base_url=BASE).article_urls == 10


# ------------------------------------------------------------------ article API (404 vs 503)


def test_archived_story_resolves_with_only_its_published_editions(world: dict[str, Any]) -> None:
    c = world["client"]
    r = c.get(f"/posts/{fp(world, 'oldbi')}")
    assert r.status_code == 200 and r.json()["available_locales"] == ["en", "ua"]
    r = c.get(f"/posts/{fp(world, 'oldua')}")
    assert r.status_code == 200 and r.json()["available_locales"] == ["ua"]


def test_unknown_and_removed_ids_are_404(world: dict[str, Any]) -> None:
    c = world["client"]
    assert c.get("/posts/0123456789abcdef").status_code == 404
    assert c.get("/posts/not-an-id").status_code == 404
    assert c.get(f"/posts/{fp(world, 'held')}").status_code == 404     # withheld in every edition


def test_archive_outage_is_503_not_a_false_404(world: dict[str, Any]) -> None:
    svc = world["svc"]

    def down(_fp: str) -> NewsItem | None:
        raise RuntimeError("could not connect to server: postgresql://user:secret@db/x")
    svc._archive = ArchiveSource(svc.list_items, enabled=True, pg_all=lambda: [], pg_get=down)
    r = world["client"].get("/posts/0123456789abcdef")
    assert r.status_code == 503 and r.headers["retry-after"] == "60"
    assert "secret" not in r.text
    # a live story still answers while the archive is down
    assert world["client"].get(f"/posts/{fp(world, 'bi')}").status_code == 200


def test_archive_errors_never_echo_the_database_url() -> None:
    def down() -> list[NewsItem]:
        raise RuntimeError("could not connect: postgresql://user:secret@db.example/x")
    src = ArchiveSource(lambda: [], enabled=True, pg_all=down, pg_get=lambda fp: None)
    with pytest.raises(ArchiveUnavailable) as exc:
        src.all()
    assert "secret" not in str(exc.value) and "<database url>" in str(exc.value)


def test_json_only_override_blocks_archive_reads_without_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CYBERALERTX_PG_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("CYBERALERTX_STORAGE_BACKEND", "json")

    def never(*_a: Any) -> Any:
        raise AssertionError("must not touch Postgres")
    src = ArchiveSource(lambda: [], pg_all=never, pg_get=never)
    with pytest.raises(ArchiveUnavailable):
        src.get("0123456789abcdef")              # -> 503, not a false 404
    with pytest.raises(ArchiveUnavailable):
        src.all()                                # -> sitemap keeps its last good copy
    monkeypatch.setenv("CYBERALERTX_STORAGE_BACKEND", "dual")
    assert ArchiveSource(lambda: [], pg_all=lambda: [], pg_get=lambda fp: None).get("0123456789abcdef") is None


def test_archive_disabled_is_the_live_store_only() -> None:
    live = [_item("a")]
    src = ArchiveSource(lambda: live, enabled=False, pg_all=lambda: [_item("b")], pg_get=lambda fp: _item("b"))
    assert src.all() == live and src.get(_item("b").fingerprint) is None


def test_feed_is_unchanged_by_the_archive(world: dict[str, Any]) -> None:
    ids = {p["id"] for p in world["client"].get("/posts?language=en&limit=50").json()["items"]}
    assert fp(world, "oldbi") not in ids                    # archive stories are pages, not feed items


def test_seo_endpoints_are_not_routed_publicly() -> None:
    """nginx proxies only /posts, /healthz, /admin, /feedback to the API, so /seo
    and /internal are loopback-only. Guard the shipped config against drift."""
    conf = Path(__file__).resolve().parents[1] / "ops"
    texts = [p.read_text(errors="ignore") for p in conf.rglob("*nginx*") if p.is_file()]
    for t in texts:
        assert "/seo" not in t and "/internal" not in t



# ------------------------------------------------------------------ Phase 1.1: O86, O88, O89 (API side)


def test_sitemap_carries_its_checksum_so_the_site_can_prove_it_is_whole(world: dict[str, Any]) -> None:
    import hashlib

    r = world["client"].get("/seo/sitemap.xml")
    assert r.status_code == 200
    assert r.headers["x-sitemap-sha256"] == hashlib.sha256(r.content).hexdigest()
    assert int(r.headers["content-length"]) == len(r.content)
    assert r.text.count("<url>") == int(r.headers["x-sitemap-urls"])


def test_api_503_names_its_reason_apart_from_transport_failures(world: dict[str, Any]) -> None:
    svc = world["svc"]

    def boom() -> list[NewsItem]:
        raise RuntimeError("timeout")
    svc._archive = ArchiveSource(svc.list_items, enabled=True, pg_all=boom, pg_get=lambda fp: None)
    r = world["client"].get("/seo/sitemap.xml")
    assert r.status_code == 503 and r.headers["x-sitemap-status"] == "unavailable"
    assert r.headers["x-sitemap-reason"] == "inventory_failed"
    assert "x-sitemap-sha256" not in r.headers


def test_stored_meta_cut_mid_json_recovers_from_the_document(tmp_path: Path) -> None:
    store = SitemapStore(tmp_path / "seo")
    xml = build_xml(_inv(3), base_url=BASE, now=NOW)
    store.save(xml, {"sha256": "x"})
    store.meta_path.write_text('{"url_count": 16, "sha256": "ab', encoding="utf-8")   # truncated JSON
    loaded = store.load(base_url=BASE)
    assert loaded is not None and loaded[0] == xml and loaded[1]["recovered"] is True
    assert loaded[1]["sha256"] == __import__("hashlib").sha256(xml).hexdigest()


def test_inventory_pages_are_pinned_to_one_snapshot(world: dict[str, Any]) -> None:
    c = world["client"]
    first = c.get("/seo/inventory?limit=2").json()
    ok = c.get(f"/seo/inventory?limit=2&cursor=2&snapshot={first['snapshot']}")
    assert ok.status_code == 200 and ok.json()["snapshot"] == first["snapshot"]
    stale = c.get("/seo/inventory?limit=2&cursor=2&snapshot=0000000000000000")
    assert stale.status_code == 409 and stale.json()["snapshot"] == first["snapshot"]
    assert stale.headers["cache-control"] == "no-store"


def test_fallback_template_edition_is_served_but_not_indexable(world: dict[str, Any]) -> None:
    body = world["client"].get(f"/posts/{fp(world, 'raw')}").json()
    assert body["available_locales"] == ["en"]               # readers still get the page
    assert body["editions"] == {"en": {"generated_by": "rule_based", "indexable": False,
                                       "reason": "fallback_template"}}
    assert body["generated_by"] == "rule_based"


def test_reviewed_editions_are_indexable_and_match_the_sitemap(world: dict[str, Any]) -> None:
    c = world["client"]
    sitemap = c.get("/seo/sitemap.xml").text
    for key in ("bi", "en", "ua", "rb", "raw", "oldbi", "oldua"):
        body = c.get(f"/posts/{fp(world, key)}").json()
        for loc, status in body["editions"].items():
            listed = f"/{loc}/threat/{fp(world, key)}<" in sitemap
            assert status["indexable"] is listed, (key, loc)
    bi = c.get(f"/posts/{fp(world, 'bi')}").json()["editions"]
    assert bi["en"]["indexable"] and bi["ua"]["indexable"] and bi["en"]["generated_by"] == "anthropic"


def test_template_becomes_indexable_by_itself_once_the_ai_render_exists(world: dict[str, Any]) -> None:
    c, raw = world["client"], world["items"]["raw"]
    assert c.get(f"/posts/{raw.fingerprint}").json()["editions"]["en"]["indexable"] is False
    _publish(world["cache"], raw, "en")
    after = c.get(f"/posts/{raw.fingerprint}").json()
    assert after["editions"]["en"] == {"generated_by": "anthropic", "indexable": True, "reason": ""}


def test_revision_is_stable_and_changes_with_the_answer(world: dict[str, Any]) -> None:
    c, en_only = world["client"], world["items"]["en"]
    one = c.get(f"/posts/{en_only.fingerprint}").json()
    two = c.get(f"/posts/{en_only.fingerprint}").json()
    assert len(one["revision"]) == 16 and one["revision"] == two["revision"]
    _publish(world["cache"], en_only, "ua")                 # the UA edition appears
    three = c.get(f"/posts/{en_only.fingerprint}").json()
    assert three["available_locales"] == ["en", "ua"] and three["revision"] != one["revision"]


def test_publishing_payload_is_unchanged_by_the_page_fields(world: dict[str, Any]) -> None:
    """The publishers hash `render()`; editions/revision exist only on /posts/{id}."""
    payload = world["svc"].render(world["items"]["bi"])
    assert "editions" not in payload and "revision" not in payload
