"""CLI entry point.

Usage:
    python -m cyberalertx.main once          # one fetch cycle, exit
    python -m cyberalertx.main run           # scheduled loop (default)
    python -m cyberalertx.main top --limit 10
    python -m cyberalertx.main review list
    python -m cyberalertx.main review approve FP:LOCALE
    python -m cyberalertx.main review score-archive
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
from datetime import datetime
from typing import Any, Callable, Sequence

from apscheduler.schedulers.blocking import BlockingScheduler

from .config import SETTINGS
from .models import NewsItem
from .pipeline.orchestrator import Pipeline
from .sources.registry import build_sources
from .storage import build_news_repository
from .storage.json_store import JsonNewsStore


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    # httpx logs every request URL at INFO. For the Telegram publisher that URL
    # embeds the bot token (`/bot<token>/sendMessage`), which would leak the
    # secret into journald. Quiet it to WARNING — the request URLs carry no
    # diagnostic value the app doesn't already log itself.
    logging.getLogger("httpx").setLevel(logging.WARNING)


def _build_pipeline() -> Pipeline:
    """Build the ingest pipeline used by `once` and `run`.

    This pipeline is **deterministic-only**. It never calls Anthropic
    under any env configuration. The single AI entry point in the system
    is `generate --use-llm`; keeping that as the only place AI runs makes
    cost predictable and the mental model simple:

        once       →  free (RSS + keyword scoring + ranking)
        generate   →  LLM journalist render, requires --use-llm (default
                      engine: local `claude` CLI; legacy Haiku API path
                      available via CYBERALERTX_AI_PROVIDER=anthropic)
        serve      →  free (cache + rule-based fallback)

    The legacy AI relevance classifier in `pipeline/relevance.py` is
    intact for possible revival but no longer wired in. The deterministic
    scoring layer (NEGATIVE_TOKENS + threshold 3) filters cleanly enough
    for the gray zone in practice.
    """
    # Storage backend chosen by CYBERALERTX_STORAGE_BACKEND. Default = JSON
    # (current behavior). When set to `dual`, every upsert fans out to
    # Postgres as a shadow write — reads stay on JSON.
    repo = build_news_repository(
        storage_path=SETTINGS.storage_path,
        max_items=SETTINGS.max_items_retained,
    )
    sources = build_sources()
    return Pipeline(sources=sources, repository=repo, cve_check=_cve_check())


def _cve_check() -> Callable[[Sequence[NewsItem]], object] | None:
    """The ingest cycle's CVE record check (NVD / CVE.org, read-only lookups,
    a bounded number per cycle). `CYBERALERTX_CVE_CHECK=0` turns it off; CVE
    IDs then stay unlinked until it runs again."""
    if (os.getenv("CYBERALERTX_CVE_CHECK") or "1").strip().lower() in ("0", "false", "no", "off"):
        return None
    from .intel.cve_records import CVE_RECORDS, ids_from_items, refresh

    path = SETTINGS.storage_path.parent / CVE_RECORDS
    budget = int(os.getenv("CYBERALERTX_CVE_CHECK_PER_CYCLE", "25"))

    def check(items: Sequence[NewsItem]) -> object:
        report = refresh(path, ids_from_items(items), max_lookups=budget)
        if report.checked or report.errors:
            logging.getLogger(__name__).info("cve records: %s", report.summary())
        return report

    return check


def cmd_once(_args: argparse.Namespace) -> int:
    pipeline = _build_pipeline()
    result = pipeline.run_once()
    print(result)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    pipeline = _build_pipeline()
    interval = args.interval or SETTINGS.fetch_interval_minutes
    if not 1 <= interval <= 240:
        print(f"interval out of range (1-240): {interval}", file=sys.stderr)
        return 2

    scheduler = BlockingScheduler(timezone="UTC")
    # Kick one cycle immediately so the first run doesn't wait `interval` min.
    # Done BEFORE add_job so its log line appears before "scheduler started".
    pipeline.run_once()
    # NB: do NOT pass `next_run_time=None` — that tells APScheduler "never
    # fire this job," which is exactly the bug we hit (job sat dormant for
    # 10h while only the explicit kick above had ever run). Letting the
    # parameter default to undefined makes APScheduler compute the next
    # fire time as `now + interval`, which is what we actually want.
    scheduler.add_job(
        pipeline.run_once,
        "interval",
        minutes=interval,
        id="cyberalertx-cycle",
        max_instances=1,
        coalesce=True,
    )

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: scheduler.shutdown(wait=False))

    logging.getLogger(__name__).info("scheduler started; interval=%dmin", interval)
    scheduler.start()
    return 0


def cmd_top(args: argparse.Namespace) -> int:
    repo = JsonNewsStore(SETTINGS.storage_path, max_items=SETTINGS.max_items_retained)
    items = sorted(repo.all(), key=lambda i: i.threat_score, reverse=True)[: args.limit]
    output = [i.to_public_dict() for i in items]
    json.dump(output, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    """Start the FastAPI server (uvicorn).

    Reads the current items.json on every request, so a pipeline cycle
    running alongside the API is picked up without restart.
    """
    import uvicorn

    uvicorn.run(
        "cyberalertx.api.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info" if not args.verbose else "debug",
    )
    return 0


def _record_render_outcomes(backoff: Any, generator: Any, cache: Any, item: NewsItem,
                            locales: list[str], now: Any) -> None:
    """After render(): a locale now in the cache succeeded, one still missing
    failed (its AI text was rejected or the provider failed)."""
    for locale in locales:
        if cache.get(item.fingerprint, locale) is not None:
            backoff.record_success(item.fingerprint, locale)
            continue
        reason = getattr(generator, "last_failures", {}).get((item.fingerprint, locale), "not cached")
        w = backoff.record_failure(item.fingerprint, locale, now, reason)
        when = (f"next try after {w.retry_at:%Y-%m-%d %H:%M}Z" if w.retry_at is not None
                else "no automatic retry (generate --ignore-backoff)")
        print(f"[cyberalertx generate] {item.fingerprint}/{locale} not rendered ({reason}); "
              f"failure {w.failures}, {when}", file=sys.stderr)


def _render_priority(now: datetime) -> Callable[[NewsItem], tuple[bool, float, float, datetime]]:
    """Sort key (use reverse=True) for the order generate renders in (O96).

    Stories still inside the publish window (48 h by default) come first,
    since only they can still be posted; within each group the most important
    story goes first (threat, then actionability, then recency, the feed's
    order). With `--limit 1` an hourly run used to take the newest story, so
    a celebrity crypto sale was rendered while a critical Apache flaw waited.
    """
    from datetime import timedelta

    from .publish.orchestrator import PublishPolicy
    cutoff = now - timedelta(hours=PublishPolicy.from_env().window_hours)
    return lambda i: (i.published_at >= cutoff, i.threat_score, i.actionability_score, i.published_at)


def cmd_generate(args: argparse.Namespace) -> int:
    """Render any missing (fingerprint, locale) pairs into the AI cache.

    Token-thrift contract (the reason this command exists):
      * We walk the store, compute the `(fingerprint, required_locales)`
        manifest each item needs (asymmetric multilingual rule — EN-source
        items need en+ua, UA-source items need ua only).
      * For every (fingerprint, locale) pair, we check the AI cache. If
        it's there → SKIP (zero API calls).
      * Only the genuinely-missing pairs get rendered. The renderer goes
        through `_PostService.render()` so cache keys match what `/posts`
        will read.
      * `--dry-run` reports what would be rendered without touching the
        API. Use this before every real run to confirm the budget.

    Scope is the homepage window, minus duplicates, out_of_scope and
    weak-signal needs_review items. `--limit N` caps how many stories get a
    new render, taken in `_render_priority` order: postable stories first,
    then the most important (O96).

    MVP default is offline — rule-based, no API calls. Pass `--use-llm`
    to enable the configured provider. The default engine is the local
    `claude` CLI (Claude Code headless, reusing its own login — no
    ANTHROPIC_API_KEY). Set CYBERALERTX_AI_PROVIDER=anthropic to switch
    back to the Haiku 4.5 API path (requires `ANTHROPIC_API_KEY`).
    """
    from datetime import timezone

    from .ai.generator import build_default_generator, describe_mode
    from .api.app import _PostService, _within_homepage_window

    generator = build_default_generator(use_llm=args.use_llm or None)
    if args.audience:
        generator._prefer_audience = args.audience  # noqa: SLF001
    if args.language:
        generator._force_language = args.language   # noqa: SLF001
    svc = _PostService(generator=generator)

    now = datetime.now(timezone.utc)
    all_items = svc.list_items()
    in_window = [i for i in all_items if _within_homepage_window(i, now)]
    # Never spend tokens rendering later coverage of a story we already have
    # a post for — the feed collapses it to a corroboration line anyway, so
    # the render would be paid for and then never shown.
    duplicates_skipped = sum(1 for i in in_window if getattr(i, "duplicate_of", ""))
    in_window = [i for i in in_window if not getattr(i, "duplicate_of", "")]
    # Relevance gate: never write a brief for news classified out_of_scope
    # (product launches, game trailers, weekly digests). The item stays in the
    # store with its classification; an editor can override it with
    # `python -m cyberalertx.tools.stories relevance-override`.
    from .pipeline.relevance import is_renderable, is_weak_signal
    out_of_scope_skipped = sum(1 for i in in_window if not is_renderable(i))
    in_window = [i for i in in_window if is_renderable(i)]
    if out_of_scope_skipped:
        print(f"[generate] skipped {out_of_scope_skipped} out_of_scope item(s)")
    # needs_review only for a weak signal (no security subject in the
    # headline, e.g. a 5G launch): not worth an hourly render slot (O96).
    weak_skipped = sum(1 for i in in_window if is_weak_signal(i))
    in_window = [i for i in in_window if not is_weak_signal(i)]
    if weak_skipped:
        print(f"[generate] skipped {weak_skipped} weak-signal needs_review item(s)")
    in_window.sort(key=_render_priority(now), reverse=True)

    if not in_window:
        print("no items in store — run `once` first", file=sys.stderr)
        return 1

    # Build the "missing manifest" by walking items in render-priority order and
    # accumulating only those with at least one un-cached locale. `--limit`
    # then caps the number of *new* items we render, not the number of
    # items we scan. This lets `generate --limit 5` always produce 5 fresh
    # AI posts (assuming the store has 5 uncached items in the window),
    # which is the intuitive "give me 5 more" semantics operators expect.
    #
    # Previously `--limit N` meant "top-N newest, render any of them that
    # need it" — which produced 0 work whenever the newest N were already
    # cached, even though items #6, #7, ... were still missing.
    cache = getattr(generator, "_cache", None)
    target_new = args.limit if args.limit and args.limit > 0 else None

    missing_pairs: list[tuple[object, str]] = []
    cache_hits = 0
    items_to_render: list[NewsItem] = []  # ordered, deduped, capped at target_new

    refresh = bool(getattr(args, "refresh", False))

    # Retry backoff (ai/render_backoff.py): an edition whose AI render keeps
    # failing waits 6/12/24 h, then stops, instead of taking every hourly
    # slot. Only for real AI runs: an offline run never caches anything, and
    # `--refresh` re-renders on purpose.
    from .ai.render_backoff import RenderBackoff
    from .config import DATA_DIR
    backoff = (RenderBackoff(DATA_DIR)
               if getattr(generator, "_provider", None) is not None and not refresh else None)
    ignore_backoff = bool(getattr(args, "ignore_backoff", False))
    backoff_waiting = 0

    for item in in_window:
        required = _required_locales_for(item, args.language)
        item_missing: list[str] = []
        item_waiting: list[str] = []
        for locale in required:
            cached = cache is not None and cache.get(item.fingerprint, locale) is not None
            if cached and not refresh:
                cache_hits += 1
                continue
            if backoff is not None and not ignore_backoff and backoff.waiting(item.fingerprint, locale, now):
                item_waiting.append(locale)
                continue
            # `--refresh`: treat a cached pair as missing so an improved
            # prompt actually re-runs. The cache key has no prompt version
            # in it, so without this a contract change can never reach a
            # post that already exists.
            item_missing.append(locale)
        backoff_waiting += len(item_waiting)
        if not item_missing:
            continue
        # render() tries every missing locale of the story, so one that is
        # still waiting is attempted with it; its outcome is recorded too.
        item_missing += item_waiting
        # This item needs at least one new render.
        items_to_render.append(item)
        for locale in item_missing:
            missing_pairs.append((item, locale))
        if target_new is not None and len(items_to_render) >= target_new:
            break

    missing_items = items_to_render

    scope_label = (
        f"limit {target_new} new" if target_new else f"all {len(in_window)} window items"
    )
    print(
        f"[cyberalertx generate] {describe_mode(generator)}  scope={scope_label}\n"
        f"                       cache_hits={cache_hits}  "
        f"missing_keys={len(missing_pairs)}  "
        f"items_to_render={len(missing_items)}  "
        f"duplicate_stories_skipped={duplicates_skipped}  "
        f"backoff_waiting={backoff_waiting}",
        file=sys.stderr,
    )

    if args.dry_run:
        print(
            "[cyberalertx generate] --dry-run: not calling API. "
            f"Would render {len(missing_pairs)} (fingerprint, locale) pairs.",
            file=sys.stderr,
        )
        return 0

    if not missing_pairs:
        print("[cyberalertx generate] nothing to do — every required key is cached.", file=sys.stderr)
        return 0

    if refresh and cache is not None and not hasattr(cache, "delete"):
        # Checked before anything is deleted or rendered. Every backend in
        # tree implements `delete`, but a custom one might not, and failing
        # here beats a traceback halfway through a 300-render run.
        print(
            f"[cyberalertx generate] --refresh unsupported: "
            f"{type(cache).__name__} has no delete(). Aborting; nothing changed.",
            file=sys.stderr,
        )
        return 1

    # Under `--refresh` the delete happens per item, immediately before that
    # item is re-rendered — NOT in one sweep up front.
    #
    # The sweep is what you reach for first and it takes the site down. The
    # API's generator has its provider force-nulled for cost safety, so a
    # deleted-but-not-yet-rendered item yields None from `render_if_cached`
    # and vanishes from the feed. Deleting all 376 pairs up front would empty
    # the live feed and refill it over the hours the run takes. Per item, at
    # most one post is missing at any moment, and a crash leaves the rest
    # stale rather than gone.
    refresh_dropped = 0

    # Drive only items that have at least one missing locale through
    # render(). render() iterates all required locales for the item, but
    # generate() inside it will cache-hit anything already populated, so
    # we never burn tokens on an already-rendered locale.
    rendered: list[dict[str, Any]] = []
    by_provenance: dict[str, int] = {}
    locales_by_item: dict[str, list[str]] = {}
    for pending_item, pending_locale in missing_pairs:
        fingerprint = getattr(pending_item, "fingerprint", "")
        locales_by_item.setdefault(fingerprint, []).append(pending_locale)

    for index, item in enumerate(missing_items, start=1):
        # Editor decisions survive a refresh (O28): a rejected edition is not
        # deleted (so it is not re-rendered), an approved one keeps its
        # approval on the new text, and is restored if the re-render fails.
        previous: dict[str, Any] = {}
        if refresh and cache is not None:
            from .ai.review import keep_on_refresh
            for locale in locales_by_item.get(item.fingerprint, []):
                old = cache.get(item.fingerprint, locale)
                if keep_on_refresh(old):
                    continue
                previous[locale] = old
                if cache.delete(item.fingerprint, locale):
                    refresh_dropped += 1
        try:
            payload = svc.render(item)
        except Exception as exc:
            print(f"  render failed for {item.fingerprint}: {exc}", file=sys.stderr)
            if backoff is not None and cache is not None:
                _record_render_outcomes(backoff, generator, cache, item,
                                        locales_by_item.get(item.fingerprint, []), now)
            if cache is not None:
                for locale, old in previous.items():
                    if old is not None and (old.review_status or "auto") == "approved" \
                            and cache.get(item.fingerprint, locale) is None:
                        cache.set(item.fingerprint, locale, old)
            continue
        if backoff is not None and cache is not None:
            _record_render_outcomes(backoff, generator, cache, item,
                                    locales_by_item.get(item.fingerprint, []), now)
        if previous and cache is not None:
            from .ai.review import carry_review_decision
            for locale, old in previous.items():
                carry_review_decision(cache, item.fingerprint, locale, old)
        if refresh:
            # Progress matters here: a full refresh is a multi-hour run and
            # an operator watching a silent terminal cannot tell it apart
            # from a hang.
            print(
                f"  [{index}/{len(missing_items)}] {item.fingerprint} "
                f"{payload.get('generated_by', '?')}",
                file=sys.stderr,
            )
        rendered.append(payload)
        prov = payload.get("generated_by", "?")
        by_provenance[prov] = by_provenance.get(prov, 0) + 1

    if backoff is not None:
        backoff.prune(now)
        backoff.save()

    if args.print_only:
        json.dump(rendered, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        summary = [
            {
                "id": r["id"],
                "source": r["source"],
                "source_language": r["source_language"],
                "available_locales": r["available_locales"],
                "threat_level": r["threat_level"],
                "generated_by": r["generated_by"],
            }
            for r in rendered
        ]
        json.dump(summary, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        print(
            "[cyberalertx generate] generated_by: " +
            ", ".join(f"{k}={v}" for k, v in sorted(by_provenance.items())),
            file=sys.stderr,
        )
    if refresh:
        print(
            f"[cyberalertx generate] --refresh: replaced {refresh_dropped} "
            f"cached render(s) across {len(rendered)} item(s).",
            file=sys.stderr,
        )
    return 0


def _required_locales_for(item: NewsItem, forced_language: str | None) -> tuple[str, ...]:
    """Mirror the asymmetric render rule in api/app.py:render(). Kept here
    as a private helper so `cmd_generate` doesn't need to import the full
    `_PostService.render` machinery just to introspect required locales."""
    if forced_language in ("en", "ua"):
        return (forced_language,)
    source_lang = item.language if item.language in ("en", "ua") else "en"
    return ("ua",) if source_lang == "ua" else ("en", "ua")


def cmd_publish_telegram(args: argparse.Namespace) -> int:
    """Publish qualifying AI-rendered posts to the Telegram channels.

    Selects already-rendered posts above the configured severity/urgency bar
    from trusted/verified sources, skips anything already in the publish
    ledger, and sends the rest. Never calls Anthropic (reuses the cost-safe
    `_PostService`). `--dry-run` prints what would be sent without touching
    Telegram — run it before the first real fire to confirm the selection.
    """
    from .publish.service import publish_once

    result = publish_once(
        limit=args.limit if args.limit and args.limit > 0 else None,
        language=args.language,
        dry_run=args.dry_run,
    )
    print(f"[cyberalertx publish-telegram] {result}", file=sys.stderr)
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    """Editorial review queue: list, approve, reject, score the archive.

    `list` / `approve` / `reject` go through the configured cache backend
    (JSON, plus Postgres under dual-write), exactly like the /admin/review
    page. `score-archive` reads the JSON files directly and never writes to
    them — it only writes its own report.
    """
    from .ai.config import AI_SETTINGS
    from .ai.review import apply_decision, parse_key, post_key, review_mode

    if args.review_cmd == "score-archive":
        return _review_score_archive(args)

    from .storage import build_threat_post_cache
    cache = build_threat_post_cache(AI_SETTINGS.cache_path)

    if args.review_cmd == "list":
        statuses = (("auto", "pending", "approved", "rejected") if args.status == "all"
                    else (args.status,))
        posts = [p for p in cache.all() if (p.review_status or "auto") in statuses]
        posts.sort(key=lambda p: str((p.quality or {}).get("scored_at") or ""), reverse=True)
        print(f"[cyberalertx review] mode={review_mode()} status={args.status} "
              f"count={len(posts)}", file=sys.stderr)
        for post in posts[: args.limit]:
            q = post.quality or {}
            reasons = "; ".join(q.get("review_reasons") or [])[:120]
            line = "\t".join([post_key(post), post.review_status,
                               f"score={q.get('score', '-')}", post.title[:80]])
            print(line + (f"\n    {reasons}" if reasons else ""))
        return 0

    try:
        fingerprint, locale = parse_key(args.key)
    except ValueError as exc:
        print(f"[cyberalertx review] {exc}", file=sys.stderr)
        return 2
    reviewer = args.by or _cli_user()
    try:
        post = apply_decision(cache, fingerprint, locale, args.review_cmd, reviewer)
    except KeyError:
        print(f"[cyberalertx review] no cached post {fingerprint}:{locale}", file=sys.stderr)
        return 1
    except RuntimeError as exc:  # SecondaryWriteError: JSON saved, Postgres not
        print(f"[cyberalertx review] WARNING: {exc}", file=sys.stderr)
        return 2
    print(f"[cyberalertx review] {fingerprint}:{locale} -> {post.review_status} "
          f"by {post.reviewed_by} at {post.reviewed_at}", file=sys.stderr)
    return 0


def _cli_user() -> str:
    import getpass
    try:
        return f"cli:{getpass.getuser()}"
    except Exception:  # pragma: no cover - no passwd entry in a container
        return "cli"


def _review_score_archive(args: argparse.Namespace) -> int:
    """Score every cached post without modifying anything; write a report."""
    from pathlib import Path

    from .ai.cache import ThreatPostCache
    from .ai.config import AI_SETTINGS
    from .ai.fact_sheet import FactSheetCache
    from .ai.review_report import format_summary, score_archive
    from .ai.scorecard import review_threshold
    from .config import DATA_DIR

    # Raw JSON cache on purpose — not the dual-write factory. Read-only, so
    # Postgres is never contacted, and nothing is ever `set` on it.
    cache = ThreatPostCache(AI_SETTINGS.cache_path)
    items = {i.fingerprint: i for i in JsonNewsStore(
        SETTINGS.storage_path, max_items=SETTINGS.max_items_retained).all()}
    sheets = FactSheetCache(AI_SETTINGS.fact_sheet_path)

    def sheet_for(fp: str) -> Any:
        entry = sheets.get(fp)
        return entry.sheet if entry is not None and entry.status == "ok" else None

    threshold = args.threshold if args.threshold is not None else review_threshold()
    report = score_archive(cache.all(), items, threshold=threshold, sheet_for=sheet_for)
    out = Path(args.out) if args.out else DATA_DIR / "editorial" / "archive_scores.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(format_summary(report))
    print(f"\n[cyberalertx review] wrote {len(report['posts'])} post scores to {out}",
          file=sys.stderr)
    return 0


def cmd_dedup(args: argparse.Namespace) -> int:
    """Backfill story keys over the existing store.

    New items get clustered at ingest, but everything already on disk
    predates the feature and carries no `story_key`. This walks the whole
    store once, assigns keys, and reports every story that has more than one
    article so the grouping can be eyeballed before it's committed.

    Read-only by default — pass `--apply` to write. That default is
    deliberate: a bad merge hides real advisories from readers, so the
    grouping should be reviewed at least once per corpus.
    """
    from .config import SETTINGS
    from .pipeline.dedup import assign_story_keys
    from .storage.json_store import JsonNewsStore

    store = JsonNewsStore(SETTINGS.storage_path, max_items=SETTINGS.max_items_retained)
    items = store.all()
    if not items:
        print("store is empty — run `once` first", file=sys.stderr)
        return 1

    clusters = assign_story_keys(items)
    multi = [c for c in clusters if len(c.members) > 1]
    collapsed = sum(len(c.members) - 1 for c in multi)

    for cluster in sorted(multi, key=lambda c: -len(c.members)):
        members = [i for i in items if i.story_key == cluster.key]
        canonical = next((i for i in members if not i.duplicate_of), members[0])
        print(f"\n[{len(members)} articles] {canonical.source}: {canonical.title}")
        for m in members:
            if m.fingerprint != canonical.fingerprint:
                print(f"    duplicate  {m.source}: {m.title}")

    print(
        f"\n[cyberalertx dedup] {len(items)} articles -> {len(clusters)} stories "
        f"({len(multi)} multi-source, {collapsed} articles collapsed)",
        file=sys.stderr,
    )

    if not args.apply:
        print(
            "[cyberalertx dedup] --dry-run (default): nothing written. "
            "Re-run with --apply to persist.",
            file=sys.stderr,
        )
        return 0

    # `upsert_many` only refreshes scores for items it already knows, so
    # write through the store's cache directly and flush once.
    for item in items:
        store._cache[item.fingerprint] = item  # noqa: SLF001 — backfill tool
    store._flush()  # noqa: SLF001
    print(f"[cyberalertx dedup] wrote story keys for {len(items)} items.", file=sys.stderr)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cyberalertx", description="CyberAlertX data layer")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("once", help="Run one fetch/filter/rank cycle and exit")

    run_p = sub.add_parser("run", help="Run continuously on a schedule")
    run_p.add_argument("--interval", type=int, default=None, help="Minutes between cycles (1-240)")

    top_p = sub.add_parser("top", help="Print top-N stored items as JSON")
    top_p.add_argument("--limit", type=int, default=10)

    gen_p = sub.add_parser(
        "generate",
        help="Run the AI layer over stored items to produce ThreatPosts",
    )
    gen_p.add_argument(
        "--limit", type=int, default=0,
        help="If >0, narrow scope to top-N items by homepage_score. "
             "Default (0) processes the WHOLE store, but already-cached "
             "(fingerprint, locale) pairs are skipped — so it's still cheap.",
    )
    gen_p.add_argument("--language", choices=["en", "ua"], default=None,
                       help="Force output language (default: per item)")
    gen_p.add_argument("--audience", default=None,
                       help="Prefer a specific audience template (e.g. developers)")
    gen_p.add_argument("--print-only", action="store_true",
                       help="Print full ThreatPosts instead of compact summary")
    gen_p.add_argument("--use-llm", action="store_true",
                       help="Opt in to the configured LLM provider for this run "
                            "(default: offline rule-based generation)")
    gen_p.add_argument(
        "--dry-run", action="store_true",
        help="Report what would be rendered without calling any API. "
             "Use this before every real run to confirm the token budget.",
    )
    gen_p.add_argument(
        "--ignore-backoff", action="store_true",
        help="Also try editions whose AI render failed recently "
             "(data/ai_render_backoff.json); a success clears their backoff.",
    )
    gen_p.add_argument(
        "--refresh", action="store_true",
        help="Re-render pairs that are ALREADY cached, discarding the old "
             "text. The cache key carries no prompt version, so this is the "
             "only way a prompt/contract improvement reaches posts that "
             "already exist. Costs a full render per pair — pair it with "
             "--limit and run --dry-run first.",
    )

    tg_p = sub.add_parser(
        "publish-telegram",
        help="Publish qualifying AI-rendered posts to the Telegram channels",
    )
    tg_p.add_argument(
        "--limit", type=int, default=0,
        help="Max sends per channel this run (default: from "
             "CYBERALERTX_TELEGRAM_LIMIT / 5).",
    )
    tg_p.add_argument("--language", choices=["en", "ua"], default=None,
                      help="Restrict to a single channel locale (default: all "
                           "configured channels).")
    tg_p.add_argument(
        "--dry-run", action="store_true",
        help="Print the messages that would be sent without calling Telegram. "
             "Run this before the first real publish to confirm selection.",
    )

    dd_p = sub.add_parser(
        "dedup",
        help="Backfill story-cluster keys over the existing store",
    )
    dd_p.add_argument(
        "--apply", action="store_true",
        help="Write the assigned story keys. Without this the command only "
             "prints the grouping it would apply.",
    )

    rv_p = sub.add_parser("review", help="Editorial review queue (list / approve / reject / score)")
    rv_sub = rv_p.add_subparsers(dest="review_cmd", required=True)
    rv_list = rv_sub.add_parser("list", help="List posts by review status (default: pending)")
    rv_list.add_argument("--status", default="pending",
                         choices=["pending", "approved", "rejected", "auto", "all"])
    rv_list.add_argument("--limit", type=int, default=50)
    for verb in ("approve", "reject"):
        vp = rv_sub.add_parser(verb, help=f"{verb.capitalize()} one post (FINGERPRINT:LOCALE)")
        vp.add_argument("key", help="e.g. d33a9ec3b29273d0:ua")
        vp.add_argument("--by", default="", help="Reviewer name (default: cli:$USER)")
    rv_score = rv_sub.add_parser(
        "score-archive",
        help="Score every cached post WITHOUT modifying the cache; write a JSON report",
    )
    rv_score.add_argument("--out", default="",
                          help="Report path (default: data/editorial/archive_scores.json)")
    rv_score.add_argument("--threshold", type=int, default=None,
                          help="needs_review threshold (default: CYBERALERTX_REVIEW_THRESHOLD "
                               "or the scorecard default)")

    serve_p = sub.add_parser("serve", help="Start the HTTP API (FastAPI/uvicorn)")
    serve_p.add_argument("--host", default="127.0.0.1",
                         help="Bind address (default 127.0.0.1; use 0.0.0.0 to expose)")
    serve_p.add_argument("--port", type=int, default=8000)
    serve_p.add_argument("--reload", action="store_true",
                         help="Auto-reload on code changes (dev only)")

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)

    return {
        "once": cmd_once,
        "run": cmd_run,
        "top": cmd_top,
        "generate": cmd_generate,
        "publish-telegram": cmd_publish_telegram,
        "dedup": cmd_dedup,
        "review": cmd_review,
        "serve": cmd_serve,
    }[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
