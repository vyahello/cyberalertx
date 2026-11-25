"""A category correction must never change which story an article belongs to.

25 Nov 2026: correcting the Inception article (BleepingComputer) from ransomware
to phishing merged it with Okta's INCEPTION leak-site article (The Hacker News)
in staging. Cause: dedup RULE E merges two articles that share a rare name
unless their category families differ; the stored ransomware category was the
only thing keeping the two stories apart, and the first override wrote the
correction into `NewsItem.category`, which clustering reads.

Now the correction is `NewsItem.editorial_category` (presentation: API, image,
channel wording) and `category` stays the classifier's value. Real articles
(same URLs, so the same fingerprints and story keys as production).
"""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from cyberalertx.models import NewsItem
from cyberalertx.pipeline import category as C
from cyberalertx.pipeline import dedup

INCEPTION_KEY, OKTA_KEY = "s:dd727fa5922c78", "s:8d15a563de373b"
NOW = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)


def articles() -> list[NewsItem]:
    inception = NewsItem(
        title="New Inception extortion gang launches large-scale vishing campaign", source="BleepingComputer",
        url="https://www.bleepingcomputer.com/news/security/new-inception-extortion-gang-launches-large-scale-vishing-campaign/",
        published_at=datetime(2026, 11, 24, 18, 21, 20, tzinfo=timezone.utc), language="en", category="ransomware",
        raw_content="A newly formed data extortion group named 'Inception' has been linked to a large-scale campaign "
                    "that targets single sign-on (SSO) credentials of multiple global brands and firms. [...]",
        source_tier="trusted")
    okta = NewsItem(
        title="Okta Links ShinyHunters-Associated Vishing Group to New INCEPTION Data Leak Site",
        source="The Hacker News", url="https://thehackernews.com/2026/11/okta-links-shinyhunters-associated.html",
        published_at=datetime(2026, 11, 24, 11, 28, 21, tzinfo=timezone.utc), language="en", category="phishing",
        raw_content="A threat cluster previously assessed to be affiliated with the ShinyHunters extortion crew may "
                    "have rebranded and continued operations under a new name called INCEPTION, according to Okta's "
                    "Threat Intelligence team. The cluster, dubbed O-UNC-053, is characterized by the use of voice "
                    "phishing (aka vishing) attacks to trick targets into entering credentials in phishing pages.",
        source_tier="trusted")
    assert (inception.fingerprint, okta.fingerprint) == ("347042e7abf2992c", "c4ed564253ff3bb5")
    return [inception, okta]


def corrected(items: list[NewsItem], tmp_path: Path) -> list[NewsItem]:
    """Load the articles through the store with the operator's correction recorded."""
    from cyberalertx.storage.json_store import JsonNewsStore
    d = tmp_path / "data"
    (d / "stories").mkdir(parents=True, exist_ok=True)
    (d / "items.json").write_text(json.dumps({"items": [{"fingerprint": i.fingerprint, **i.to_storage_dict()}
                                                        for i in items]}), encoding="utf-8")
    C.save_category_override(d / "stories" / C.CATEGORY_OVERRIDES, "347042e7abf2992c", "phishing", "ransomware",
                             "vishing campaign against SSO credentials; no ransomware")
    return sorted(JsonNewsStore(d / "items.json").all(), key=lambda i: i.published_at, reverse=True)


def keys(items: list[NewsItem]) -> dict[str, str]:
    work = copy.deepcopy(items)
    dedup.assign_story_keys(work)
    return {i.fingerprint: i.story_key for i in work}


def intel_keys(items: list[NewsItem]) -> dict[str, str]:
    from cyberalertx.intel.story import build_stories
    return {m.fingerprint: s.key for s in build_stories(copy.deepcopy(items)) for m in s.members}


# ---------------------------------------------------------------- 1-3: identity and no merge

def test_the_correction_is_editorial_only(tmp_path: Path) -> None:
    inception = next(i for i in corrected(articles(), tmp_path) if i.fingerprint == "347042e7abf2992c")
    assert inception.category == "ransomware"                 # what clustering reads: unchanged
    assert inception.editorial_category == "phishing"         # what readers see
    assert C.editorial_category(inception) == "phishing"
    assert "editorial_category" not in inception.to_storage_dict()     # never written to items.json


@pytest.mark.parametrize("assign", [keys, intel_keys], ids=["ingest-clustering", "intel-engine"])
def test_inception_and_okta_stay_separate_stories_with_their_keys(tmp_path: Path, assign: Any) -> None:
    before = assign(articles())
    after = assign(corrected(articles(), tmp_path))
    assert before == after == {"347042e7abf2992c": INCEPTION_KEY, "c4ed564253ff3bb5": OKTA_KEY}


def test_why_it_merged_the_classifier_category_is_a_clustering_input() -> None:
    """Documents the root cause: had the correction gone into `category`, RULE E would merge them."""
    items = articles()
    items[0].category = "phishing"
    merged = keys(items)
    assert merged["347042e7abf2992c"] == merged["c4ed564253ff3bb5"]


def test_the_feed_duplicate_collapse_keeps_both(tmp_path: Path) -> None:
    work = corrected(articles(), tmp_path)
    dedup.assign_story_keys(work)
    out, extra = dedup.collapse_duplicates(work)
    assert {i.fingerprint for i in out} == {"347042e7abf2992c", "c4ed564253ff3bb5"}
    assert all(not v for v in extra.values())                  # neither is listed as the other's extra source


# ---------------------------------------------------------------- 4-5: publication jobs keep their keys

def test_existing_jobs_keep_their_story_keys_and_no_job_is_created(tmp_path: Path) -> None:
    from cyberalertx.publish.jobs import JobStore
    from cyberalertx.publish.orchestrator import PublishPolicy, plan
    from tests.test_publication import Bot, dests, settings, view
    from tests.test_threads import source_for

    def run_plan(items: list[NewsItem], store: JobStore) -> Any:
        work = copy.deepcopy(items)
        dedup.assign_story_keys(work)
        return plan(source_for(*work), store, now=NOW, settings=settings(), destinations=dests(tmp_path, Bot()),
                    view=view(*work), policy=PublishPolicy())

    store = JobStore(tmp_path / "jobs.json")
    first = run_plan(articles(), store)                          # the jobs as they exist today
    jobs_before = {j.job_id: j.to_dict() for j in store.all()}
    assert any(k.startswith(INCEPTION_KEY + ":") for k in jobs_before)
    second = run_plan(corrected(articles(), tmp_path / "c"), store)   # after the correction
    assert second.created == []                                  # no new job
    assert {j.job_id: j.to_dict() for j in store.all()} == jobs_before   # same ids, same records, same history
    assert not any(k.startswith(OKTA_KEY + ":") and "347042e7abf2992c" in str(v) for k, v in jobs_before.items())
    _ = first


# ---------------------------------------------------------------- 6: each story keeps its own image record

def test_each_story_keeps_its_own_image_record_and_inception_gets_the_vishing_scene(tmp_path: Path) -> None:
    from cyberalertx.intel.story import build_stories
    from cyberalertx.media.renderer import plan_for
    stories = {s.key: s for s in build_stories(corrected(articles(), tmp_path))}
    assert set(stories) >= {INCEPTION_KEY, OKTA_KEY}
    assert [m.fingerprint for m in stories[INCEPTION_KEY].members] == ["347042e7abf2992c"]
    assert [m.fingerprint for m in stories[OKTA_KEY].members] == ["c4ed564253ff3bb5"]
    p = plan_for(stories[INCEPTION_KEY])
    assert p.brief.scene == "vishing_sso" and p.brief.category == "phishing"
    # the image record is keyed by the story: illus:s:dd727fa5922c78 stays Inception's alone
    assert f"illus:{stories[INCEPTION_KEY].key}" == "illus:" + INCEPTION_KEY


def test_the_api_shows_the_editorial_category(tmp_path: Path) -> None:
    inception = next(i for i in corrected(articles(), tmp_path) if i.fingerprint == "347042e7abf2992c")
    okta = next(i for i in corrected(articles(), tmp_path / "o") if i.fingerprint == "c4ed564253ff3bb5")
    assert C.editorial_category(inception) == "phishing" and C.editorial_category(okta) == "phishing"
    assert inception.category != okta.category                   # the clustering veto between them stays in place
