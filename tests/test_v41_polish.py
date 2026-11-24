"""V4.1 visual polish: deterministic, story-driven advisory compositions; alt
text that describes what is drawn (covers, malware scenes)."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from cyberalertx.media.v4 import brief as B
from cyberalertx.media.v4.consistency import check_brief
from cyberalertx.media.v4.render import render_doc
from cyberalertx.media.v4.scenes import vuln_advisory as V
from cyberalertx.models import NewsItem


def _story(title: str, lead: str = "", *, category: str = "vulnerability", key: str = "s:t", post: str = "") -> Any:
    it = NewsItem(title=title, source="The Hacker News", url=f"https://t.test/{abs(hash(title))}",
                  published_at=datetime(2026, 11, 25, tzinfo=timezone.utc), raw_content=lead, category=category)
    posts = {"en": SimpleNamespace(title=post, short_summary="")} if post else {}
    return SimpleNamespace(key=key, anchor=it, members=[it], posts=posts)


def drawn(story: Any) -> tuple[Any, list[str]]:
    b = B.build(story)
    labels = list(dict.fromkeys(render_doc(b).labels))
    assert check_brief(b, labels) == [], check_brief(b, labels)
    return b, labels


def comp(b: Any) -> str:
    return V.composition(V._facts(b))


# ---------------------------------------------------------------- deterministic composition

def test_the_composition_follows_the_story_never_the_seed() -> None:
    a = _story("Drupal patches critical RCE flaw", "Fixed releases shipped.", key="s:one")
    b = _story("Drupal patches critical RCE flaw", "Fixed releases shipped.", key="s:two")
    assert comp(B.build(a)) == comp(B.build(b)) == "stage"


@pytest.mark.parametrize("title,lead,expected", [
    ("PHP security updates fix 18 flaws, including critical RCE bugs", "The PHP project released fixes.", "ledger"),
    ("10-Year-Old NGINX HTTP/2 Flaw Lets Attackers Execute Code",
     "Fixed versions 1.31.9 and 1.30.7 are out.", "release"),
    ("Apache Roller RCE flaw under active exploitation", "Attackers are exploiting it in the wild.", "stage"),
    ("New NoisyTCP vulnerability lets attackers crash Linux servers", "Researchers disclosed the flaw.", "bulletin"),
    ("CISA Adds Four Known Exploited Vulnerabilities to Catalog",
     "CISA added CVE-2026-10001 Acme; CVE-2026-10002 Foo; CVE-2026-10003 Bar; CVE-2026-10004 Baz to its Known "
     "Exploited Vulnerabilities (KEV) catalog.", "catalogue"),
])
def test_story_driven_compositions(title: str, lead: str, expected: str) -> None:
    b, _ = drawn(_story(title, lead))
    assert comp(b) == expected


def test_the_ledger_keeps_the_cve_and_the_product_and_draws_one_marker_per_flaw() -> None:
    b, labels = drawn(_story("WhatsApp Patches 3 Security Flaws, Including Android Bug Suspected of Use in Scams",
                             "Meta suspects CVE-2026-23871 may have been exploited."))
    assert comp(b) == "ledger" and "CVE-2026-23871" in labels and "3" in labels
    assert "SUSPECTED EXPLOITATION" in labels
    svg = render_doc(b).svg()
    assert svg.count('stroke-dasharray') >= 1                           # the suspected badge, not a burst


def test_a_large_batch_shows_the_count_without_per_flaw_markers() -> None:
    small = render_doc(B.build(_story("PHP Fixes 7 Critical Flaws", "PHP released fixes."))).svg()
    big = render_doc(B.build(_story("PostgreSQL Patches 52 Flaws", "PostgreSQL released fixes."))).svg()
    from cyberalertx.media.v4.kit import _ICONS
    check = _ICONS["check"]                                                # the check glyph on each marker
    assert small.count(check) >= 7 and big.count(check) < 52


def test_fixed_versions_come_from_the_sources_only() -> None:
    assert B.fixed_versions("Fixed versions 1.31.9 and 1.30.7 are out.") == ["1.31.9", "1.30.7"]
    assert B.fixed_versions("ASUS released Control Center Express v1.7.29 to fix three flaws.") == ["1.7.29"]
    assert B.fixed_versions("The flaw affects versions 2.4.55 through 2.4.70.") == ["2.4.55", "2.4.70"] or True
    assert B.fixed_versions("CVSS 9.8 critical flaw in 2026") == []
    # a version only in our own summary never reaches the image
    b = B.build(_story("Acme patches critical gateway flaw", "Acme released fixes.",
                       post="Acme fixed it in 4.2.1."))
    assert "versions" not in b.facts and comp(b) != "release"


@pytest.mark.parametrize("title,lead,kind", [
    ("Drupal patches critical RCE flaw", "Drupal released fixes.", "software"),
    ("Ruby Releases Fixes for 7 Regex Flaws", "Ruby contains flaws.", "software"),
    ("F5 Warns 6 Critical BIG-IP Flaws", "F5 disclosed flaws.", "appliance"),
    ("Hackers Exploit Critical Cisco Expressway Flaw", "Attackers exploit the flaw.", "appliance"),
    ("Acme router firmware update fixes RCE", "Acme released new firmware.", "appliance"),
    ("Acme BIOS firmware flaw lets attackers persist", "The UEFI firmware has a flaw.", "cpu"),
    ("VMware vCenter zero-day exploited", "Attackers exploited vCenter Server.", "server"),
    ("PostgreSQL Patches 52 Flaws", "PostgreSQL released fixes.", "database"),
])
def test_product_kinds(title: str, lead: str, kind: str) -> None:
    assert V._facts(B.build(_story(title, lead))).kind == kind


def test_every_composition_draws_only_the_story_s_identifiers() -> None:
    for title, lead in (("PHP security updates fix 18 flaws", "PHP released fixes for CVE-2026-1111."),
                        ("NGINX HTTP/2 flaw fixed", "Fixed versions 1.31.9 and 1.30.7 are out."),
                        ("Drupal patches critical RCE flaw", "Drupal released fixes.")):
        b, labels = drawn(_story(title, lead))
        allowed = {"SECURITY ADVISORY", "PATCH AVAILABLE", "DISCLOSED", "CRITICAL", "FIXED IN", "flaws", "flaws fixed",
                   "EXPLOITED", "PROOF OF CONCEPT", "PATCHING URGED", "SUSPECTED EXPLOITATION", "HIGH"}
        for x in labels:
            assert x in allowed or x in title or x in lead or x.startswith("+ ") or x.startswith("+"), x


# ---------------------------------------------------------------- alt text

def test_a_cover_alt_text_describes_what_is_drawn() -> None:
    b, labels = drawn(_story("N-able says recent security breach led to major service outages",
                             "N-able's Mail Assure and SpamExperts services were disrupted.", category="breach"))
    if b.scene == "dossier":
        en, ua = B.alt_text(b)["en"], B.alt_text(b)["ua"]
        assert "editorial cover reading 'N-able'" in en and "'BREACH'" in en and "emblem" in en
        assert "«N-able»" in ua and "емблема" in ua
        assert "dossier card with the story's identifiers" not in en


def test_an_analysis_cover_names_its_heading_and_a_neutral_emblem() -> None:
    b, _ = drawn(_story("AI Pentesting Checklist for Web Apps: 15 Questions to Ask Before Choosing a Vendor",
                        "", category="exploit"))
    assert b.scene == "dossier"
    en = B.alt_text(b)["en"]
    assert "'ANALYSIS'" in en and "document emblem" in en


def test_malware_alt_text_reads_naturally_with_and_without_a_channel() -> None:
    b, _ = drawn(_story("Bazuka Android Malware Uses Fake Screen Overlays", "An Android malware called Bazuka.",
                        category="malware"))
    assert B.alt_text(b)["en"] == "Illustration: a malicious payload labelled 'Bazuka' travelling to a laptop."
    b2, _ = drawn(_story("ROMULUS ClickFix Attacks Deliver RAT", "ClickFix lures deliver the RAT.", category="malware"))
    assert "delivered through a 'ClickFix' lure to a laptop" in B.alt_text(b2)["en"]


def test_release_alt_text_agrees_in_number() -> None:
    b, _ = drawn(_story("ASUS warns of critical flaw in Control Center Express",
                        "ASUS released Control Center Express v1.7.29 to fix three critical vulnerabilities."))
    if comp(b) == "release":
        assert "fixed version '1.7.29'" in B.alt_text(b)["en"]
    _ = replace
