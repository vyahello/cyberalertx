"""Cybersecurity category classification (rule-based v1).

Contract:
    classify(text) -> (category: str, confidence: float in [0, 1])

Why rule-based first:
  * deterministic — same input always yields the same label, easy to test
  * inspectable — when a story is mis-categorized, you can read the rule
  * zero cost — no model load, no network call, no GPU

How to upgrade to AI later:
  Replace `classify()` (or wrap it) with an LLM/embedding-based classifier
  that returns the same tuple shape. The orchestrator's `categorize_all()`
  call site doesn't change.

Category set is fixed by the product spec. "other" is the bucket for items
that pass the relevance filter but don't fit a named category.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Iterable, List, Mapping, Tuple

from ..models import NewsItem
from .keywords import count_keyword_hits

# Per-category keyword vocabulary. English + a starter set of Ukrainian terms.
# Order of dict keys defines priority on ties — most specific first.
# Use trailing `*` for Slavic stems (covers case/number inflections).
CATEGORY_KEYWORDS: Mapping[str, frozenset[str]] = {
    "zero-day": frozenset({
        "zero-day", "zero day", "0-day", "0day", "zeroday",
        "нульового дня",
    }),
    # Ransomware only. Plain "extortion" / "вимагачі" is not enough: data-extortion
    # gangs (Inception, ShinyHunters) steal and threaten without encrypting
    # anything, and a vishing campaign by one is phishing, not ransomware.
    "ransomware": frozenset({
        "ransomware", "ransom", "double extortion",
        "lockbit", "blackcat", "alphv", "conti", "clop", "royal ransomware",
        "програма-вимагач*", "програми-вимагач*", "програму-вимагач*", "програмою-вимагач*",
        "програм-вимагач*", "програмами-вимагач*", "програмах-вимагач*", "рансомвар*", "рансомвер*",
        "шифрувальник*",
    }),
    "spyware": frozenset({
        "spyware", "stalkerware", "surveillance", "pegasus", "predator",
        "шпигунське по", "шпигунська програма", "шпигун*",
    }),
    "botnet": frozenset({
        "botnet", "ddos", "command and control", "c2 server", "c&c server",
        "ботнет",
    }),
    "phishing": frozenset({
        "phishing", "phish", "smishing", "vishing", "spear phishing",
        "credential harvesting", "lookalike domain", "fake login",
        "фішинг*",
    }),
    "social engineering": frozenset({
        "social engineering", "pretexting", "impersonation",
        "business email compromise", "bec scam",
        "соціальна інженерія", "соцінженерія",
    }),
    "exploit": frozenset({
        "exploit", "exploited", "exploits", "exploitation",
        "remote code execution", "rce", "actively exploited",
        "експлойт*", "експлуат*",
    }),
    "vulnerability": frozenset({
        "vulnerability", "vulnerabilities", "vuln", "cve-", "flaw",
        "advisory", "advisories", "patch", "patched",
        "вразлив*", "уразлив*",
    }),
    "breach": frozenset({
        "breach", "breached", "data breach",
        "злам*",
    }),
    "data leak": frozenset({
        "data leak", "data leaks", "leaked database", "exposed database",
        "exfiltrated", "exfiltration", "stolen data", "credentials exposed",
        "витік даних", "викрадено дані", "витік",
    }),
    "malware": frozenset({
        "malware", "trojan", "rootkit", "worm", "rat", "infostealer",
        "stealer", "loader", "dropper", "backdoor",
        "шкідливе по", "шкідлива програма", "троян*", "шкідлив*",
    }),
    "scam": frozenset({
        "scam", "scams", "scammer", "fraud", "investment scam",
        "romance scam", "tech support scam",
        "шахрай*",
    }),
}

# Tokenizer that copes with hyphenated keywords (zero-day) and ascii+cyrillic.
_TOKEN_RE = re.compile(r"[^\W_]+(?:-[^\W_]+)*", flags=re.UNICODE)


def classify(text: str) -> Tuple[str, float]:
    """Return (category, confidence).

    Confidence is `winner_hits / total_hits` across all categories.
    A clean single-category match → 1.0. Mixed signals → lower.
    """
    if not text:
        return "other", 0.0
    text_lower = text.lower()
    tokens = set(_TOKEN_RE.findall(text_lower))

    scores = {
        cat: count_keyword_hits(kws, text_lower, tokens)
        for cat, kws in CATEGORY_KEYWORDS.items()
    }
    total = sum(scores.values())
    if total == 0:
        return "other", 0.0
    # Pick highest score; ties broken by the priority order baked into
    # CATEGORY_KEYWORDS dict insertion order (most-specific first).
    best_cat = max(CATEGORY_KEYWORDS.keys(), key=lambda c: scores[c])
    best_score = scores[best_cat]
    if best_score == 0:
        return "other", 0.0
    confidence = best_score / total
    return best_cat, confidence


def categorize_item(item: NewsItem) -> NewsItem:
    """In-place enrichment: assign category + category_confidence."""
    category, confidence = classify(f"{item.title}\n{item.raw_content}")
    item.category = category
    item.category_confidence = confidence
    return item


def categorize_all(items: Iterable[NewsItem]) -> List[NewsItem]:
    return [categorize_item(i) for i in items]


# ---------------------------------------------------------------- category corrections

#: `data/stories/category_overrides.json`: an operator's editorial correction of
#: an article's category, recorded by `tools.stories recategorize` from the
#: current rules (`classify`). Applied whenever the store is loaded, as
#: `NewsItem.editorial_category` only: the classifier's `category` stays as it
#: was, because story clustering reads it (dedup RULE E vetoes a rare-name merge
#: across category families). A correction therefore changes what readers see
#: (API, image, channel wording) and never which story an article belongs to.
#: items.json is never edited.
CATEGORY_OVERRIDES = "category_overrides.json"
VALID_CATEGORIES = frozenset(CATEGORY_KEYWORDS) | {"other"}


def load_category_overrides(path: Path) -> dict[str, dict[str, str]]:
    """`{fingerprint: {"category", "previous", "reason", "at"}}`; missing or broken file -> {}."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    entries = raw.get("overrides") if isinstance(raw, dict) else None
    if not isinstance(entries, dict):
        return {}
    return {str(fp): {k: str(v) for k, v in e.items()} for fp, e in entries.items()
            if isinstance(e, dict) and e.get("category") in VALID_CATEGORIES}


def save_category_override(path: Path, fingerprint: str, category: str, previous: str, reason: str) -> None:
    """Record one correction (atomic write). Never touches items.json."""
    if category not in VALID_CATEGORIES:
        raise ValueError(f"unknown category {category!r}")
    from datetime import datetime, timezone

    entries = load_category_overrides(path)
    entries[fingerprint] = {"category": category, "previous": previous, "reason": reason,
                            "at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, dir=str(path.parent),
                                     prefix=".category_overrides.", suffix=".tmp") as tmp:
        json.dump({"version": 1, "overrides": entries}, tmp, ensure_ascii=False, indent=1)
        tmp_name = tmp.name
    os.replace(tmp_name, path)


def apply_category_overrides(items: Iterable[NewsItem], overrides: Mapping[str, Mapping[str, str]]) -> int:
    """Set the editorial category in memory (never `category`). Returns how many items it touched."""
    n = 0
    for item in items:
        entry = overrides.get(item.fingerprint)
        if entry:
            item.editorial_category = entry["category"]
            n += 1
    return n


def editorial_category(item: object) -> str:
    """The category readers see: the operator's correction, else the classifier's."""
    return str(getattr(item, "editorial_category", "") or getattr(item, "category", "") or "other")


__all__ = [
    "CATEGORY_KEYWORDS",
    "CATEGORY_OVERRIDES",
    "apply_category_overrides",
    "editorial_category",
    "load_category_overrides",
    "save_category_override",
    "classify",
    "categorize_item",
    "categorize_all",
]
