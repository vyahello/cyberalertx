"""O96/O97: generate renders the most important postable story first, skips
weak-signal stories, and the relevance gates no longer drop real security news.

The headlines and feed text below are the real ones from 5-7 Dec 2026."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from cyberalertx.models import NewsItem
from cyberalertx.pipeline.filter import is_relevant, relevance_score
from cyberalertx.pipeline.relevance import (
    WEAK_SIGNAL_REASON,
    classify_scope,
    is_renderable,
    is_weak_signal,
)
from tests.test_render_backoff import MockProvider, _generate, _story


def _rendered(cache: object, item: NewsItem) -> bool:
    return cache.get(item.fingerprint, "en") is not None  # type: ignore[attr-defined]


# ------------------------------------------------------------ O96: render order

def test_the_most_important_story_is_rendered_first_not_the_newest(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 7 Dec: a celebrity crypto sale (threat 9) went out ahead of a critical
    # Apache flaw (35) and an exploited Azure flaw (46).
    gossip = replace(_story("gossip", 1), threat_score=9.0, actionability_score=0.1)
    apache = replace(_story("apache", 7), threat_score=35.3)
    azure = replace(_story("azure", 3), threat_score=46.1)
    provider = MockProvider()
    rc, cache = _generate(monkeypatch, tmp_path, [gossip, apache, azure], provider)
    assert rc == 0
    assert _rendered(cache, azure)
    assert not _rendered(cache, apache) and not _rendered(cache, gossip)   # --limit 1 still means one


def test_a_story_that_can_still_be_posted_beats_an_older_more_severe_one(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Only stories inside the 48 h publish window can still reach Telegram and
    # Threads, so a three-week-old story never takes the hourly slot from them.
    old_severe = replace(_story("old", 24 * 21), threat_score=90.0)
    fresh = replace(_story("fresh", 2), threat_score=20.0)
    rc, cache = _generate(monkeypatch, tmp_path, [old_severe, fresh], MockProvider())
    assert rc == 0
    assert _rendered(cache, fresh) and not _rendered(cache, old_severe)


def test_equal_importance_falls_back_to_the_newest(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    new, old = _story("new", 1), _story("old", 5)
    rc, cache = _generate(monkeypatch, tmp_path, [old, new], MockProvider())
    assert rc == 0
    assert _rendered(cache, new) and not _rendered(cache, old)


# ------------------------------------------------------- O96: weak-signal skip

KYIVSTAR = NewsItem(
    title="«Київстар» розширив тестування 5G на всі райони Києва", source="dev.ua",
    url="https://dev.ua/news/kyivstar-5g", published_at=datetime.now(timezone.utc) - timedelta(hours=1),
    raw_content=("Мобільний оператор «Київстар» ввів в експлуатацію нові базові станції п’ятого покоління "
                 "і зробив технологію 5G доступною в усіх десяти районах столиці. Наступними містами для "
                 "розширення пілотних зон стануть Львів та Одеса."),
    language="ua", threat_score=50.0, actionability_score=0.9,
)


def test_the_5g_launch_is_a_weak_signal_and_stays_renderable_elsewhere() -> None:
    status, reason = classify_scope(KYIVSTAR)
    assert (status, reason) == ("needs_review", WEAK_SIGNAL_REASON)
    assert is_weak_signal(KYIVSTAR)
    assert is_renderable(KYIVSTAR)                      # the feed/publish gate is unchanged


def test_generate_skips_weak_signal_stories(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    weak = replace(KYIVSTAR, relevance_status="needs_review", relevance_reason=WEAK_SIGNAL_REASON)
    real = replace(_story("real", 5), threat_score=10.0)
    rc, cache = _generate(monkeypatch, tmp_path, [weak, real], MockProvider())
    assert rc == 0
    assert _rendered(cache, real)
    assert cache.get(weak.fingerprint, "ua") is None
    assert "skipped 1 weak-signal needs_review item(s)" in capsys.readouterr().out


@pytest.mark.parametrize("reason", [
    "off-topic subject (games / trailers) but headline names security evidence (hacked)",
    "security digest: several stories in one item",
])
def test_other_needs_review_stories_are_still_rendered(reason: str) -> None:
    it = replace(_story("x", 1), relevance_status="needs_review", relevance_reason=reason)
    assert not is_weak_signal(it)


def test_an_editor_override_lets_a_weak_story_through() -> None:
    it = replace(KYIVSTAR, relevance_status="needs_review", relevance_reason=WEAK_SIGNAL_REASON)
    assert not is_weak_signal(replace(it, relevance_override="in_scope"))
    assert not is_weak_signal(replace(it, relevance_override="needs_review"))


# ------------------------------------------------- O97: missed security news

def _news(title: str, body: str, source: str, language: str = "en") -> NewsItem:
    return NewsItem(title=title, source=source, url="https://e.test/x",
                    published_at=datetime.now(timezone.utc), raw_content=body, language=language)


MISSED = [
    ("GL.iNet admits using reverse shells on routers during breach response",
     "GL.iNet has confirmed it initiated reverse-shell connections to customer routers while responding to "
     "a November security breach, using an IP address security researchers had previously flagged as "
     "suspicious. [...]", "BleepingComputer", "en"),
    ("CTM360: Fake Google Play and App Store pages push casino scams", "[...]", "BleepingComputer", "en"),
    ("Google Chrome to Distrust P-256 CA Keys in March 2027 Amid Growing Cryptography Concerns",
     "Google Chrome plans to stop trusting websites whose certificate chains rely on a certificate authority "
     "(CA) key that uses ECDSA P-256, one of the most common key types on the web, starting March 15, 2027.",
     "The Hacker News", "en"),
    ("OpenAI and Anthropic Confirm Internet Cryptography Weaknesses Found During AI Model Testing",
     "Researchers at OpenAI and Anthropic separately found the cryptography weaknesses behind this week's "
     "U.S. government warning, the two companies said today. The flaws, uncovered in recent months during "
     "tests of unreleased AI models, sit in some of the cryptography the internet relies on.",
     "The Hacker News", "en"),
    ("Anthropic, OpenAI confirm flaws in cryptography securing the internet",
     "Anthropic and OpenAI have disclosed that researchers at both companies independently discovered "
     "weaknesses in cryptography currently used to secure the internet. [...]", "BleepingComputer", "en"),
    ("Anthropic та OpenAI вийшли зі спільною заявою: слабкі місця в криптографії, що захищає Інтернет, "
     "є, але перейматися не варто",
     "ШІ-компанії Anthropic та OpenAI опубілікували спільну заяву, яка має заспокоїти громадськість.",
     "dev.ua", "ua"),
]


@pytest.mark.parametrize("title, body, source, language", MISSED, ids=[m[0][:40] for m in MISSED])
def test_missed_security_stories_pass_ingest_and_are_in_scope(
        title: str, body: str, source: str, language: str) -> None:
    it = _news(title, body, source, language)
    assert relevance_score(it) >= 3 and is_relevant(it)
    assert classify_scope(it)[0] == "in_scope"


def test_a_crypto_market_story_does_not_become_security_news() -> None:
    # Mentions wallet cryptography and "зламають", but it is about a sell-off.
    it = _news("Ці монети не врятувати: чому біткоїни Сатоші тягнуть на дно криптоіндустрію",
               "Побоювання, що штучний інтелект і квантові обчислення рано чи різно зламають криптографію "
               "гаманців, стало головною причиною масштабного розпродажу криптовалют.", "itc.ua", "ua")
    assert classify_scope(it) == ("needs_review", WEAK_SIGNAL_REASON)
    assert is_weak_signal(it)


@pytest.mark.parametrize("title, body", [
    ("Fake news about the election spreads on social media", "Voters saw fake stories this week."),
    ("Bitcoin falls below $80,000 as cryptocurrency markets slide", "Crypto prices dropped sharply."),
    ("The weakness of the euro worries exporters", "The currency's weakness hit trade."),
])
def test_new_words_alone_do_not_carry_a_story(title: str, body: str) -> None:
    assert not is_relevant(_news(title, body, "Example"))
