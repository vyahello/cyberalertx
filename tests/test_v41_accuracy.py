"""V4.1 visual accuracy remediation (24 Nov review): five production images and
their counterexamples. The fixtures are the five articles' own headlines and leads.

1. WhatsApp CVE-2026-23871: "suspects may have been exploited" is never EXPLOITED.
2. SonicWall Gen 6: end of support, not exploitation; a remark about attackers in
   general is not evidence about this product.
3. NordPass (sponsored): "Still" opening the headline is not a name.
4. Ruby: Proof-of-Concept is a status, not a product.
5. Bazuka: the family name is read from "Bazuka Android Malware".
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cyberalertx.media.v4 import brief as B
from cyberalertx.media.v4.consistency import check_brief
from cyberalertx.media.v4.render import render_doc
from cyberalertx.media.v4.scenes.vuln_advisory import exploitation
from cyberalertx.models import NewsItem

FIX = json.loads((Path(__file__).parent / "fixtures" / "v41_accuracy_2026_11.json").read_text())


def _story(title: str, lead: str = "", *, source: str = "The Hacker News", category: str = "vulnerability",
           url: str = "") -> Any:
    it = NewsItem(title=title, source=source, url=url or f"https://t.test/{abs(hash(title))}",
                  published_at=datetime(2026, 11, 22, tzinfo=timezone.utc), raw_content=lead, category=category)
    return SimpleNamespace(key="s:t", anchor=it, members=[it], posts={})


def real(prefix: str) -> Any:
    title = next(t for t in FIX if t.startswith(prefix))
    f = FIX[title]
    return _story(title, f["lead"], source=f["source"], category=f["category"] or "other", url=f["url"])


def drawn(story: Any) -> tuple[Any, list[str]]:
    b = B.build(story)
    labels = list(dict.fromkeys(render_doc(b).labels))
    assert check_brief(b, labels) == [], check_brief(b, labels)      # alt text matches the drawing
    return b, labels


CONFIRMED = {"EXPLOITED", "COMPROMISE CONFIRMED", "ATTACKS OBSERVED", "CONFIRMED"}


# ---------------------------------------------------------------- 1. suspected vs confirmed exploitation

def test_whatsapp_suspected_exploitation_is_never_drawn_as_exploited() -> None:
    b, labels = drawn(real("WhatsApp Patches 3"))
    assert b.scene == "vuln_advisory"
    assert "SUSPECTED EXPLOITATION" in labels and not CONFIRMED & set(labels)
    assert "WhatsApp" in labels and ("CVE-2026-23871" in labels or "3" in labels)   # either layout: CVE or "3 flaws"
    assert "SUSPECTED EXPLOITATION" in B.alt_text(b)["en"] and "EXPLOITED'" not in B.alt_text(b)["en"]


@pytest.mark.parametrize("text,confirmed,suspected", [
    ("whatsapp said it suspects the flaw may have been exploited in connection with scam messages.", False, True),
    ("the vulnerability might have been exploited in limited attacks, the vendor said.", False, True),
    ("google says the bug is potentially being exploited in the wild.", False, True),
    ("the flaw has been actively exploited in the wild since september.", True, False),
    ("hackers exploited the zero-day to breach government networks.", True, False),
    ("cisa added the flaw to kev, citing evidence of active exploitation.", True, False),
    ("there is no evidence that the flaw has been exploited in the wild.", False, False),
    ("the bug lets attackers abuse the installer to take over sites.", False, False),
])
def test_exploitation_wording(text: str, confirmed: bool, suspected: bool) -> None:
    assert exploitation(text) == (confirmed, suspected)


def test_confirmed_exploitation_is_still_drawn_as_exploited() -> None:
    _, labels = drawn(_story("Hackers Exploit Critical Cisco Expressway Flaw CVE-2026-76466",
                             "Attackers are actively exploiting the Cisco Expressway flaw CVE-2026-76466 in the wild."))
    assert "EXPLOITED" in labels


def test_an_evidence_status_alone_never_draws_exploited() -> None:
    from dataclasses import replace
    b = B.build(_story("Acme patches critical gateway flaw CVE-2026-11111", "Acme released fixes for the flaw."))
    for status in ("compromise", "attacks_observed", "exploited", "confirmed"):
        labels = render_doc(replace(b, status=status)).labels
        assert "EXPLOITED" not in labels, status


# ---------------------------------------------------------------- 2. end of support, generic attacker remarks

def test_sonicwall_end_of_support_is_drawn_as_end_of_support() -> None:
    b, labels = drawn(real("SonicWall Warns Gen 6"))
    assert b.scene == "end_of_support"
    assert {"END OF SUPPORT", "SonicWall", "Gen 6 firewalls", "no security patches"} <= set(labels)
    assert not CONFIRMED & set(labels) and "Gen" not in labels and "+ Gen" not in labels
    assert b.scene not in B.INCIDENT_SCENES


def test_a_generic_remark_about_attackers_is_not_evidence_about_the_product() -> None:
    assert exploitation('"attackers exploit unsupported edge devices faster than ever," the vendor said.') == (
        False, False)
    assert exploitation("criminals now target legacy firewalls everywhere.") == (False, False)
    assert exploitation("attackers exploit the flaw in the sonicwall firewall.")[0] is True


@pytest.mark.parametrize("title", [
    "Microsoft reminds admins that Exchange 2016 reaches end of support in October",
    "Cisco: these routers will no longer receive security updates",
    "Fortinet says FortiOS 6.4 is end-of-life, urges upgrade",
])
def test_end_of_support_advisories_route_to_the_end_of_support_scene(title: str) -> None:
    b, labels = drawn(_story(title, "The vendor will not release further fixes."))
    assert b.scene == "end_of_support" and "END OF SUPPORT" in labels and not CONFIRMED & set(labels)


def test_a_flaw_in_a_supported_product_stays_an_advisory() -> None:
    b, _ = drawn(_story("SonicWall patches critical SMA flaw CVE-2026-22222", "SonicWall released fixed versions."))
    assert b.scene == "vuln_advisory"


# ---------------------------------------------------------------- 3. ordinary opening words

def test_still_opening_the_nordpass_headline_is_not_a_name() -> None:
    b, labels = drawn(real("Still tracking company"))
    assert "Still" not in b.entities and "You" not in b.entities
    assert "Still" not in labels and "You" not in labels


@pytest.mark.parametrize("title,context,name", [
    ("Tor releases emergency update amid ongoing DDoS attack", "The Tor Project released Tor 0.4.9.", "Tor"),
    ("Bell Canada says agentic hacker stole enterprise customer data", "Bell Canada said a hacker stole data.",
     "Bell"),
    ("Ukraine, FBI arrest ransomware gang members", "Ukraine and the FBI arrested four suspects.", "Ukraine"),
    ("Drupal patches critical RCE flaw", "The Drupal Security Team released fixes.", "Drupal"),
    ("Bitwarden fixes vault export flaw", "Details at bitwarden.com and in bitwarden's advisory.", "Bitwarden"),
    ("Acme AI assistant leaks chats", "acme's assistant leaked chats", "Acme"),
])
def test_genuine_names_opening_a_headline_are_kept(title: str, context: str, name: str) -> None:
    assert name in B.extract_entities(title, context)


@pytest.mark.parametrize("title,context,word", [
    ("Still tracking company passwords in spreadsheets? You're flying blind.", "Tracking passwords.", "Still"),
    ("Still tracking company passwords in spreadsheets? You're flying blind.", "Tracking passwords.", "You"),
    ("Five warning signs of ransomware before encryption", "Here are five signs.", "Five"),
    ("Critical Java4Shell flaw allows RCE attacks", "A critical flaw in Java.", "Critical"),
    ("Vendor data breach exposes Chase customer info", "A vendor breach exposed Chase data.", "Vendor"),
])
def test_ordinary_words_opening_a_headline_are_not_names(title: str, context: str, word: str) -> None:
    assert word not in B.extract_entities(title, context)


# ---------------------------------------------------------------- 4. Proof-of-Concept is a status

def test_ruby_proof_of_concept_is_a_status_not_a_product() -> None:
    b, labels = drawn(real("Ruby Releases Fixes"))
    assert "Proof-of-Concept" not in b.entities and not any("Proof-of-Concept" in x for x in labels)
    assert "Ruby" in labels and "PROOF OF CONCEPT" in labels and "EXPLOITED" not in labels


@pytest.mark.parametrize("word", ["Proof-of-Concept", "Zero-Day", "End-of-Life", "Pre-Auth"])
def test_status_terms_are_never_entities(word: str) -> None:
    assert word not in B.extract_entities(f"Acme Router {word} RCE Flaw Gets Fix", f"Acme Router has a {word.lower()}.")


@pytest.mark.parametrize("title,context,names", [
    ("Gen Digital patches Norton flaw", "Gen Digital released a fix for Norton.", {"Gen", "Digital", "Norton"}),
    ("PostgreSQL Patches 52 Flaws", "PostgreSQL released fixes.", {"PostgreSQL"}),
])
def test_genuine_product_names_survive(title: str, context: str, names: set[str]) -> None:
    assert names <= set(B.extract_entities(title, context))


# ---------------------------------------------------------------- 5. malware family names

def test_bazuka_family_name_is_drawn() -> None:
    b, labels = drawn(real("Bazuka Android"))
    assert b.scene == "malware_campaign" and "Bazuka" in labels and "Android" not in labels


@pytest.mark.parametrize("title,family", [
    ("New EggStreme Malware Variant Goes Silent", "EggStreme"),
    ("ROMULUS ClickFix Attacks Deliver RAT That Can Spy on Users", "ROMULUS"),
    ("Three China-Nexus Espionage Campaigns Linked Through Sparrow Malware Ecosystem", "Sparrow"),
    ("Hackers spread Vidar Windows stealer through fake updates", "Vidar"),
])
def test_named_malware_families_are_drawn(title: str, family: str) -> None:
    _, labels = drawn(_story(title, "Researchers described the malware.", category="malware"))
    assert family in labels


@pytest.mark.parametrize("title", [
    "New Android malware steals banking credentials",
    "186 Fake AI Domains Redirect Users to ClickFix Lures, Browser Malware, and Search Hijackers",
    "Researchers detail new Linux backdoor used in attacks on servers",
])
def test_an_unknown_family_keeps_the_neutral_fallback(title: str) -> None:
    b, labels = drawn(_story(title, "Researchers described the malware.", category="malware"))
    assert b.scene == "malware_campaign" and "Malware campaign" in labels
    assert not {"Android", "Browser", "Linux", "New"} & set(labels)


# ---------------------------------------------------------------- regenerating a drawing whose inputs did not change

def test_force_redraws_listed_stories_and_keeps_the_image_until_the_new_one_is_valid(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from cyberalertx.media import engine
    from cyberalertx.media.assets import MediaStore
    from tests.test_media import NOW, critical_story, fake_intel
    stories = [critical_story("s:a"), critical_story("s:b", products=("Gadget Hub",))]
    fake_intel(monkeypatch, stories)
    store = MediaStore(tmp_path / "media")
    engine.run([s.anchor for s in stories], store=store, now=NOW)
    before = {k: store.get(k).to_dict() for k in ("illus:s:a", "illus:s:b")}    # type: ignore[union-attr]
    res = engine.run([s.anchor for s in stories], store=store, now=NOW, upgrade_renderer=True,
                     only=frozenset({"s:a", "s:b"}))
    assert res.generated == [] and sorted(res.reused) == ["s:a", "s:b"]          # unchanged inputs: reused
    res = engine.run([s.anchor for s in stories], store=store, now=NOW, upgrade_renderer=True,
                     only=frozenset({"s:a"}), force=frozenset({"s:a"}))
    assert res.generated == ["s:a"]
    assert store.get("illus:s:b").to_dict() == before["illus:s:b"]               # type: ignore[union-attr]
    a = store.get("illus:s:a")
    assert a is not None and a.status == "validated" and a.storage_key == before["illus:s:a"]["storage_key"]
