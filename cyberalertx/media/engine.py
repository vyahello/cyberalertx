"""Media Engine run: cards for every eligible story, illustrations for a few.

Runs on demand (`python -m cyberalertx.tools.media run`) — no new scheduler.
It reuses the Intelligence Core for stories, scores, Top 10 and Breaking, and
the existing stores for items, renders and fact sheets.

Guarantees:
  * Never blocks publication: a story's article and its branded card do not
    depend on any illustration step; every failure is recorded and contained.
  * Cost control: at most `max_calls` provider calls per run; one illustration
    per story; an existing validated illustration is reused until its prompt
    INPUTS change (event type, confirmed exploitation, products) — headline
    edits never trigger a regeneration; failed jobs retry at most
    `max_attempts` times in total, across runs.
  * Only validated files are ever referenced by public URLs.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..models import NewsItem
from ..pipeline.signals import extract_signals
from .assets import ALLOWED_MIME, MediaAsset, MediaStore, MediaValidationError
from .cards import card_asset, site_url
from .illustrations import (
    EligibilityConfig,
    ProviderError,
    ProviderUnavailable,
    build_prompt,
    eligibility,
)
from .renderer import V4, plan_for
from .renderer import active as plan_renderer
from .renderer import render as render_plan

logger = logging.getLogger(__name__)

ILLUSTRATION_SIZE = (1536, 864)           # one 16:9 source (multiples of 16); variants are cropped
ILLUSTRATION_VARIANTS = ("article", "og", "telegram", "threads-portrait", "threads-square", "preview")


@dataclass
class MediaRunResult:
    cards: int = 0
    eligible: list[str] = field(default_factory=list)
    generated: list[str] = field(default_factory=list)
    reused: list[str] = field(default_factory=list)
    #: Stories whose Ukrainian picture was missing and has been drawn in this run.
    localized: list[str] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    failed: list[dict[str, Any]] = field(default_factory=list)
    #: Stale claims removed: an article listed by a dissolved story's image.
    released: list[dict[str, str]] = field(default_factory=list)
    calls: int = 0
    cost_usd: float = 0.0
    provider: str = "none"

    def summary(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _payload(item: NewsItem, posts: Any) -> dict[str, Any]:
    """The card-relevant slice of the API's post payload, from local stores."""
    translations: dict[str, Any] = {}
    level = ""
    for loc in ("en", "ua"):
        p = posts.get(item.fingerprint, loc) if posts is not None else None
        title = str(getattr(p, "title", "") or "") if p is not None else ""
        if title:
            translations[loc] = {"title": title}
            level = level or str(getattr(p, "threat_level", "") or "")
    return {
        "id": item.fingerprint, "translations": translations, "category": item.category,
        "threat_level": level, "published_at": item.published_at.isoformat(),
        "signals": {"active_exploitation": extract_signals(item).active_exploitation},
    }


def _illustration_urls(sha: str) -> dict[str, str]:
    aid = sha[:16]
    return {v: f"{site_url()}/media/{aid}/{v}.png" for v in ILLUSTRATION_VARIANTS}


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class Budget:
    """Spending limits for billable image generation (USD)."""
    daily_usd: float = 3.0
    monthly_usd: float = 40.0
    estimate_usd: float = 0.10     # assumed cost of the next image until real costs are recorded
    min_interval_s: float = 2.0    # rate limit between provider calls (calls are sequential)

    @classmethod
    def from_env(cls) -> "Budget":
        return cls(
            daily_usd=_env_float("CYBERALERTX_IMAGE_BUDGET_DAILY_USD", 3.0),
            monthly_usd=_env_float("CYBERALERTX_IMAGE_BUDGET_MONTHLY_USD", 40.0),
            estimate_usd=_env_float("CYBERALERTX_IMAGE_COST_ESTIMATE_USD", 0.10),
            min_interval_s=_env_float("CYBERALERTX_IMAGE_MIN_INTERVAL_S", 2.0),
        )


def spent(store: MediaStore, now: datetime) -> tuple[float, float, float]:
    """(today, this month, average cost of a successful image) from usage.jsonl."""
    path = store.root / "usage.jsonl"
    day = month = total = 0.0
    n = 0
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
                at = datetime.fromisoformat(str(e.get("at")))
            except (ValueError, TypeError):
                continue
            cost = float(e.get("cost_usd") or 0.0)
            if e.get("ok"):
                total += cost
                n += 1
            if (at.year, at.month) == (now.year, now.month):
                month += cost
                if at.date() == now.date():
                    day += cost
    return day, month, (total / n if n else 0.0)


def _record_usage(store: MediaStore, entry: Mapping[str, Any]) -> None:
    path = store.root / "usage.jsonl"
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False) + "\n")




def _draws_stored_image(plan: Any, asset: MediaAsset) -> bool:
    """True when rendering `plan` now gives the stored file byte for byte."""
    if asset.generation_method != "svg" or asset.generation_model != plan.renderer or not asset.storage_key:
        return False
    try:
        data = render_plan(plan)
    except Exception:                                    # a renderer bug keeps the stored alt text
        return False
    return hashlib.sha256(data).hexdigest() == asset.storage_key.split(".")[0]


def run(
    items: Sequence[NewsItem],
    *,
    store: MediaStore | None = None,
    sheets: Any = None,
    posts: Any = None,
    now: datetime | None = None,
    provider: Any = None,
    cfg: EligibilityConfig | None = None,
    max_calls: int | None = None,
    max_attempts: int = 3,
    timeout_s: float = 90.0,
    dry_run: bool = False,
    intel_dir: Path | None = None,
    budget: Budget | None = None,
    sleep: Any = time.sleep,
    upgrade_renderer: bool = False,
    only: frozenset[str] | None = None,
    force: frozenset[str] = frozenset(),
) -> MediaRunResult:
    """Record cards and generate due illustrations. With `only`, illustrations
    are considered for these story keys alone (the V4.1 quarantine's
    `promote`); every other story is left exactly as it is."""
    from ..intel.engine import run as intel_run

    store = store or MediaStore()
    cfg = cfg or EligibilityConfig.from_env()
    max_calls = int(os.getenv("CYBERALERTX_ILLUSTRATION_MAX_PER_RUN", "25")) if max_calls is None else max_calls
    now = now or datetime.now(timezone.utc)
    kwargs: dict[str, Any] = {"now": now, "sheets": sheets, "posts": posts, "write": False}
    if intel_dir is not None:
        kwargs["intel_dir"] = intel_dir
    intel = intel_run(items, **kwargs)
    ranks = {p["story_key"]: p["rank"] for p in intel.picks}
    breaking = {b["story_key"] for b in intel.breaking}

    # Generators, in order: a local ComfyUI worker when explicitly enabled and
    # healthy, then the server-side SVG renderer (always available, free).
    comfy = provider
    if comfy is None and os.getenv("CYBERALERTX_COMFYUI_URL"):
        try:
            from .comfyui import ComfyUIProvider
            comfy = ComfyUIProvider()
        except ProviderUnavailable as exc:
            logger.warning("media: ComfyUI disabled: %s", exc)
            comfy = None
    if comfy is not None and getattr(comfy, "name", "") == "none":
        comfy = None
    res = MediaRunResult(provider="comfyui+svg" if comfy else "svg")

    cards: list[MediaAsset] = []
    for story in intel.stories:
        if story.relevance == "out_of_scope":
            continue
        payload = _payload(story.anchor, posts)
        for loc in ("en", "ua"):
            card = card_asset(payload, loc, story.key)
            if card is not None:
                cards.append(card)
    if not dry_run and only is None:
        # A scoped run (`only`: the quarantine's promote, an edition backfill)
        # changes nothing outside its stories, card records included.
        store.put_many(cards)
    res.cards = len(cards) if only is None else 0

    budget = budget or Budget.from_env()
    day_spent, month_spent, avg_cost = spent(store, now)
    next_cost = avg_cost or budget.estimate_usd
    # Newest first: currently visible stories are served before older ones.
    ordered = sorted(intel.stories, key=lambda st: st.anchor.published_at, reverse=True)
    for story in ordered:
        if only is not None and story.key not in only:
            continue
        ev = intel.evals.get(story.key)
        elig = eligibility(story, ev, top_rank=ranks.get(story.key), breaking=story.key in breaking, cfg=cfg)
        if not elig.eligible:
            continue
        res.eligible.append(story.key)
        prompt = build_prompt(story, ev)
        plan = plan_for(story)
        alt, inputs_hash = plan.alt, plan.inputs_hash
        asset_id = f"illus:{story.key}"
        existing = store.get(asset_id)
        members = sorted(m.fingerprint for m in story.members)

        # `force`: redraw even with unchanged inputs (a scene's drawing changed
        # while its inputs did not); the current image stays until the new one is valid.
        if (existing and existing.content_hash == inputs_hash and existing.status in ("validated", "published")
                and story.key not in force):
            changed = existing.members != members or dict(existing.credit) != plan.credit
            existing.members, existing.credit = members, dict(plan.credit)
            # Alt text and image are written together: a new alt text replaces
            # the stored one only when the current code still draws exactly the
            # stored image (same bytes), so it is known to describe it.
            if dict(existing.alt_text) != alt and _draws_stored_image(plan, existing):
                existing.alt_text, changed = alt, True
            if changed and not dry_run:
                store.put(existing)
            if not dry_run:
                _keep_twin(store, story, plan, existing, res)
            res.reused.append(story.key)
            continue
        if (existing and existing.status in ("validated", "published") and not upgrade_renderer
                and existing.generation_method == "svg" and existing.generation_model
                and existing.generation_model != plan.renderer):
            # Made by an older renderer: keep it as it is. Replacing the archive
            # is an explicit, reviewed step (`tools.media backfill --batch`), never
            # a side effect of deploying a new renderer. Its own alt text stays,
            # since it describes the image actually shown.
            if existing.members != members and not dry_run:
                existing.members = members
                store.put(existing)
            res.reused.append(story.key)
            continue
        # A validated image whose regeneration failed is kept (see below); its
        # failed attempts still count towards the retry limit.
        prior = existing if existing is not None and existing.status in ("validated", "published") else None
        same_inputs_failed = existing is not None and (
            (existing.status == "failed" and existing.content_hash == inputs_hash)
            or (prior is not None and existing.failed_hash == inputs_hash))
        attempts = existing.attempts if same_inputs_failed and existing else 0
        if attempts >= max_attempts:
            res.skipped.append({"story_key": story.key, "reason": f"retry limit reached ({attempts})"})
            continue
        if res.calls >= max_calls:
            res.skipped.append({"story_key": story.key, "reason": f"per-run cap {max_calls} reached"})
            continue
        if dry_run:
            res.skipped.append({"story_key": story.key, "reason": "dry run"})
            continue

        asset = MediaAsset(
            asset_id=asset_id, story_key=story.key, asset_type="editorial_illustration",
            alt_text=alt, generation_method="svg", prompt_version=prompt.inputs["v"],
            prompt=prompt.prompt, content_hash=inputs_hash, members=members,
            status="generating", attempts=attempts + 1, license=plan.license, source=plan.source,
            credit=dict(plan.credit),
        )
        if existing is not None:
            # Carry the current file forward, so that once the new one is
            # validated the old URL is kept in `previous_storage_keys`.
            asset.storage_key = existing.storage_key
            asset.previous_storage_keys = list(existing.previous_storage_keys)
        store.put(asset)
        res.calls += 1
        img = None
        errors: list[str] = []
        if comfy is not None and day_spent + res.cost_usd <= budget.daily_usd:
            if res.calls > 1 and budget.min_interval_s > 0:
                sleep(budget.min_interval_s)
            w, h = ILLUSTRATION_SIZE
            try:
                img = comfy.generate(prompt.prompt, width=w, height=h, timeout_s=timeout_s)
                store.save_bytes(img.data, declared_mime=img.mime)     # validate before accepting
            except (ProviderError, ProviderUnavailable, MediaValidationError, TimeoutError, OSError) as exc:
                errors.append(f"comfyui: {type(exc).__name__}: {exc}"[:300])
                img = None
        if img is None:
            from .illustrations import GeneratedImage
            try:
                img = GeneratedImage(data=render_plan(plan), mime="image/svg+xml", model=plan.renderer,
                                     method="svg")
            except Exception as exc:                       # a renderer bug must not stop the run
                errors.append(f"svg: {type(exc).__name__}: {exc}"[:300])
        try:
            if img is None:
                raise MediaValidationError("; ".join(errors) or "no image")
            sha, mime, iw, ih = store.save_bytes(img.data, declared_mime=img.mime)
        except (MediaValidationError, OSError) as exc:
            error = f"{type(exc).__name__}: {exc}"[:500]
            if prior is not None:
                # Fail safely: never fall back to another renderer, never leave the
                # story without its current validated image. The failure is
                # recorded on the kept image and reported with its articles.
                kept = MediaAsset.from_dict(prior.to_dict())
                kept.failed_hash, kept.attempts = inputs_hash, asset.attempts
                kept.last_error = f"{plan.renderer} regeneration failed; the previous image is kept: {error}"[:500]
                store.put(kept)
            else:
                asset.status, asset.last_error = "failed", error
                store.put(asset)
            res.failed.append({"story_key": story.key, "error": error, "attempt": asset.attempts,
                               "renderer": plan.renderer, "articles": members,
                               "kept_previous_image": prior is not None})
            _record_usage(store, {"at": now.isoformat(), "story_key": story.key, "provider": res.provider,
                                  "ok": False, "error": asset.last_error})
            continue
        urls = _illustration_urls(sha)
        new_key = f"{sha}.{ALLOWED_MIME[mime]}"
        if asset.storage_key and asset.storage_key != new_key:
            asset.previous_storage_keys = [asset.storage_key, *[k for k in asset.previous_storage_keys
                                                                if k not in (asset.storage_key, new_key)]][:3]
        asset.storage_key = new_key
        asset.mime_type, asset.width, asset.height = mime, iw, ih
        asset.file_size = len(img.data)
        asset.generation_method = img.method
        asset.source = plan.source if img.model == plan.renderer else f"generated:{img.method}"
        if img.model != plan.renderer:                     # a ComfyUI image carries no photo credit
            asset.credit, asset.license = {}, "CyberAlertX (generated on our server)"
        asset.generation_model, asset.cost_usd = img.model, img.cost_usd
        asset.variants, asset.public_url = urls, urls["og"]
        asset.status, asset.last_error = "validated", ("; ".join(errors) if errors else "")
        if img.model == plan.renderer and plan.renderer == V4:
            asset.locale = "en"                              # its words are English (labels.py)
        store.put(asset)
        res.generated.append(story.key)
        # A new or redrawn V4.1 image gets its UA twin in the same run (same facts
        # and composition, Ukrainian words). A story whose image is reused keeps
        # its twin; only a missing one is drawn (`_keep_twin`).
        # A forced redraw covers both: the twin's inputs did not change either, so it would be kept as "current".
        got = (localize_variant(store, story, plan, asset, force=story.key in force) if asset.locale == "en"
               else "not V4")
        if got.startswith("failed"):
            res.failed.append({"story_key": story.key, "error": got, "attempt": 1, "renderer": V4,
                               "articles": members, "kept_previous_image": True, "locale": "ua"})
        if got == "not V4":
            # Artwork without text replaced it, and both editions share that: retire the
            # twin (kept, not served). A twin that could not be redrawn stays: an older
            # picture of the same story, never an empty place on the Ukrainian pages.
            _retire_twin(store, story.key, f"the English image was redrawn ({img.model}, {got})", now)
        res.cost_usd += img.cost_usd
        _record_usage(store, {"at": now.isoformat(), "story_key": story.key, "method": img.method,
                              "model": img.model, "ok": True, "cost_usd": img.cost_usd,
                              **({"fallback_from": errors} if errors else {})})
    if not dry_run:
        # With `only`, the release is limited to the selected stories' articles too.
        scope = None if only is None else {m.fingerprint for st in intel.stories if st.key in only
                                            for m in st.members}
        res.released = _release_stale_members(store, intel.stories, scope)
    return res


def _release_stale_members(store: MediaStore, stories: Sequence[Any],
                           scope: set[str] | None = None) -> list[dict[str, str]]:
    """An illustration of a story that no longer exists (articles re-clustered
    into another story) stops listing an article once that article's current
    story has a validated illustration of its own. Files and URLs are kept;
    only the stale claim on the article goes, so the article's own story's
    image is the one the site and Telegram/Threads show."""
    live = {st.key for st in stories}
    owner = {m.fingerprint: st.key for st in stories for m in st.members}
    covered: set[str] = set()
    for a in store.all():
        if (a.asset_type == "editorial_illustration" and a.status in ("validated", "published")
                and a.story_key in live):
            covered.update(fp for fp in a.members if owner.get(fp) == a.story_key)
    released: list[dict[str, str]] = []
    for a in store.all():
        if a.asset_type != "editorial_illustration" or a.story_key in live:
            continue
        drop = [fp for fp in a.members if fp in covered and (scope is None or fp in scope)]
        if drop:
            a.members = [fp for fp in a.members if fp not in covered]
            store.put(a)
            released += [{"asset": a.asset_id, "article": fp, "now": owner[fp]} for fp in drop]
    return released


def _keep_twin(store: MediaStore, story: Any, plan: Any, en_asset: MediaAsset, res: MediaRunResult) -> None:
    """The Ukrainian picture of a story whose English one is reused: it lists the
    same articles, and is drawn when it is missing or was withdrawn. A valid one is
    never redrawn here (that is `tools.media localize`)."""
    if plan.renderer != V4 or en_asset.generation_model != V4 or en_asset.locale != "en":
        return
    twin = store.get(f"illus:{story.key}:ua")
    if twin is not None and twin.status in ("validated", "published"):
        if twin.members != en_asset.members:
            twin.members = list(en_asset.members)
            store.put(twin)
        return
    got = localize_variant(store, story, plan, en_asset)
    if got in ("created", "updated"):
        res.localized.append(story.key)
    elif got.startswith("failed"):
        res.failed.append({"story_key": story.key, "error": got, "attempt": 1, "renderer": V4,
                           "articles": list(en_asset.members), "kept_previous_image": False, "locale": "ua"})


def _retire_twin(store: MediaStore, story_key: str, why: str, now: datetime) -> None:
    twin = store.get(f"illus:{story_key}:ua")
    if twin is not None and twin.status in ("validated", "published"):
        twin.status, twin.last_error = "superseded", f"superseded {now.isoformat(timespec='seconds')}: {why}"[:500]
        store.put(twin)


def localize_variant(store: MediaStore, story: Any, plan: Any, en_asset: MediaAsset, *,
                     dry_run: bool = False, force: bool = False) -> str:
    """Create or refresh the UA variant `illus:<story>:ua` of a V4.1 image: the
    same brief drawn with the renderer's Ukrainian words (media/v4/labels.py).

    Every story gets one: a scene that has no Ukrainian words yet, or that fails to
    draw in Ukrainian, is replaced by the localized editorial cover of the same
    story (names, figure and status from the same facts). On 29 Dec 2026 such a
    scene took the picture off the top story of /ua.

    Returns what happened: "created", "updated", "current", "dry run", "not V4"
    (V2/V3 artwork has no text and is shared), or "failed: ...". Files are content-addressed: artwork without renderer
    words renders identical bytes and shares the English file. `force`: redraw
    a current twin (its Ukrainian words changed while its inputs did not); the
    record keeps its id and the replaced file stays in `previous_storage_keys`."""
    if plan.renderer != V4 or en_asset.generation_model != V4:
        return "not V4"
    from .renderer import Plan
    from .v4 import brief as v4
    from .v4.labels import is_localized
    localized = is_localized(plan.brief.scene)
    ub = (plan.brief if localized else plan.brief.as_cover()).for_locale("ua")
    h = v4.inputs_hash(ub)
    aid = f"illus:{story.key}:ua"
    cur = store.get(aid)
    members = sorted(m.fingerprint for m in story.members)
    if cur is not None and cur.content_hash == h and cur.status in ("validated", "published") and not force:
        if cur.members != members and not dry_run:
            cur.members = members
            store.put(cur)
        return "current"
    if dry_run:
        return "dry run"
    try:
        try:
            data = render_plan(Plan(V4, ub, v4.alt_text(ub), h))
        except Exception as exc:
            if not localized:
                raise
            logger.warning("media: %s cannot be drawn in Ukrainian (%s: %s): using the cover", plan.brief.scene,
                           type(exc).__name__, exc)
            ub = plan.brief.as_cover().for_locale("ua")
            h = v4.inputs_hash(ub)
            data = render_plan(Plan(V4, ub, v4.alt_text(ub), h))
        sha, mime, w, ht = store.save_bytes(data, declared_mime="image/svg+xml")
    except Exception as exc:                       # never breaks the English image or the run
        return f"failed: {type(exc).__name__}: {exc}"[:300]
    key = f"{sha}.{ALLOWED_MIME[mime]}"
    prev = [] if cur is None else [k for k in [cur.storage_key, *cur.previous_storage_keys] if k and k != key][:3]
    urls = _illustration_urls(sha)
    store.put(MediaAsset(
        asset_id=aid, story_key=story.key, asset_type="editorial_illustration", locale="ua",
        storage_key=key, previous_storage_keys=prev, public_url=urls["og"], variants=urls, mime_type=mime,
        width=w, height=ht, file_size=len(data), alt_text=v4.alt_text(ub), source=plan.source,
        license=plan.license, credit=dict(plan.credit), generation_method="svg", generation_model=V4,
        prompt_version=en_asset.prompt_version, content_hash=h, members=members, status="validated",
        attempts=1))
    return "updated" if cur is not None else "created"


def localize_existing(items: Sequence[Any], *, store: MediaStore | None = None, sheets: Any = None, posts: Any = None,
                      now: datetime | None = None, apply: bool = False, limit: int = 0,
                      only: frozenset[str] | None = None, force: frozenset[str] = frozenset()) -> dict[str, Any]:
    """The migration step for images drawn before per-edition images: give each
    live story's current V4.1 image its UA twin (`localize_variant`). Dry run
    unless `apply`; at most `limit` new twins (0 = no limit); `only` = these
    story keys. English records are never changed. A twin is made only when the
    stored English image is what the current code draws for the story (same
    inputs hash), so the two images match; others are reported, not touched."""
    from ..intel.engine import run as intel_run
    store = store or MediaStore()
    now = now or datetime.now(timezone.utc)
    intel = intel_run(list(items), now=now, sheets=sheets, posts=posts, write=False)
    rows: list[dict[str, str]] = []
    made = 0
    for story in sorted(intel.stories, key=lambda st: st.anchor.published_at, reverse=True):
        if only is not None and story.key not in only:
            continue
        en = store.get(f"illus:{story.key}")
        if en is None or en.status not in ("validated", "published"):
            continue
        row = {"story": story.key, "asset": en.storage_key[:16], "renderer": en.generation_model}
        if en.generation_model != V4:
            rows.append({**row, "result": "shared (no text in the artwork)"})
            continue
        plan = plan_for(story)
        if plan.renderer != V4 or plan.inputs_hash != en.content_hash:
            rows.append({**row, "result": "not current (the English image is redrawn first)"})
            continue
        row["scene"] = plan.brief.scene
        if limit and made >= limit and apply:
            rows.append({**row, "result": "left for the next batch"})
            continue
        redraw = story.key in force
        got = localize_variant(store, story, plan, en, dry_run=not apply, force=redraw)
        if got in ("created", "updated", "dry run"):
            made += 1
            if got == "dry run":
                got = "would redraw" if redraw and store.get(f"illus:{story.key}:ua") is not None else "would create"
        if apply and got in ("created", "updated") and en.locale != "en":
            en.locale = "en"                      # the legacy record's words are English: say so
            store.put(en)
        ua = store.get(f"illus:{story.key}:ua")
        rows.append({**row, "result": got, **({"ua_asset": ua.storage_key[:16]} if ua is not None and apply else {})})
    by: dict[str, int] = {}
    for r in rows:
        by[r["result"]] = by.get(r["result"], 0) + 1
    return {"applied": apply, "by_result": by, "stories": rows}


def illustration_payload(store: MediaStore, fingerprint: str, locale: str = "en") -> dict[str, Any] | None:
    """The illustration block the public API adds to a post for one edition —
    only for a validated illustration of the story this article belongs to.
    The website (hero, cards, article) and Telegram/Threads all read it, each
    for the edition it serves (`media.illustrations[locale]`)."""
    a = store.illustration_for_member(fingerprint, locale)
    if a is None:
        return None
    out: dict[str, Any] = {"asset_id": a.storage_key.split(".")[0][:16], "width": a.width, "height": a.height,
                           "alt": dict(a.alt_text), "generated": True}
    if a.credit:
        # A verified library photograph: its credit travels with the image.
        out["credit"] = dict(a.credit)
    return out


def backfill_plan(items: Sequence[NewsItem], *, store: MediaStore | None = None, posts: Any = None,
                  sheets: Any = None, now: datetime | None = None, intel_dir: Path | None = None,
                  max_attempts: int = 3) -> dict[str, Any]:
    """Read-only: how many public stories need an illustration, and what it would cost."""
    from ..intel.engine import run as intel_run

    store = store or MediaStore()
    now = now or datetime.now(timezone.utc)
    cfg = EligibilityConfig.from_env()
    budget = Budget.from_env()
    kwargs: dict[str, Any] = {"now": now, "sheets": sheets, "posts": posts, "write": False}
    if intel_dir is not None:
        kwargs["intel_dir"] = intel_dir
    intel = intel_run(items, **kwargs)

    eligible = done = failed_final = 0
    todo: list[str] = []
    reasons: dict[str, int] = {}
    sizes: list[int] = []
    owner: dict[str, str] = {}
    shared: list[str] = []
    for story in sorted(intel.stories, key=lambda st: st.anchor.published_at, reverse=True):
        if not eligibility(story, intel.evals.get(story.key), cfg=cfg).eligible:
            continue
        eligible += 1
        plan = plan_for(story)
        inputs_hash = plan.inputs_hash
        a = store.get(f"illus:{story.key}")
        if a and a.storage_key:
            sizes.append(int(a.file_size or 0))
            prev = owner.setdefault(a.storage_key, story.key)
            if prev != story.key:
                shared.append(f"{prev} / {story.key}")
        if a and a.content_hash == inputs_hash and a.status in ("validated", "published"):
            done += 1
            continue
        if a and a.status == "failed" and a.content_hash == inputs_hash and a.attempts >= max_attempts:
            failed_final += 1
            continue
        todo.append(story.key)
        if a is None:
            why = "no illustration yet"
        elif a.status == "failed":
            why = "previous attempt failed"
        elif a.generation_method == "svg" and a.generation_model and a.generation_model != plan.renderer:
            why = f"renderer change ({a.generation_model} -> {plan.renderer})"
        else:
            why = "story facts changed since the image was made"
        reasons[why] = reasons.get(why, 0) + 1
    day, month, _avg = spent(store, now)
    return {"public_stories_eligible": eligible, "with_validated_illustration": done,
            "failed_at_retry_limit": failed_final, "to_generate": len(todo),
            "method": "comfyui (if healthy) else svg" if os.getenv("CYBERALERTX_COMFYUI_URL") else "svg",
            "cost_usd": 0.0,
            "replacement_reasons": reasons,
            "assets_shared_between_stories": shared,
            "renderer": plan_renderer(),
            "estimated_cpu_seconds": round(0.05 * len(todo), 1),
            "estimated_storage_mb": round((sum(sizes) / max(len(sizes), 1)) * len(todo) / 1e6, 2),
            "spent_today_usd": round(day, 4), "spent_this_month_usd": round(month, 4),
            "budget_daily_usd": budget.daily_usd, "budget_monthly_usd": budget.monthly_usd,
            "next": todo[:10]}


__all__ = ["Budget", "ILLUSTRATION_SIZE", "ILLUSTRATION_VARIANTS", "MediaRunResult", "backfill_plan",
           "illustration_payload", "localize_existing", "localize_variant", "run", "spent"]
