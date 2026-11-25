"""Reader Experience & Editorial Quality V1 (25 Nov 2026): backend regressions.

Evidence states that a reader sees on the website (SonicWall end of support is
not an observed attack; an exposed credential set is not an attack), the
ransomware category rule (data extortion and vishing are not ransomware), one
event shown once on the front page (`event_peers`), and the Threads writer's
new form/integrity gates, replayed on the real published drafts that prompted
them (fixtures/rx1_threads_drafts.json).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from cyberalertx.models import NewsItem
from cyberalertx.pipeline import evidence as EV
from cyberalertx.pipeline.category import classify
from cyberalertx.threads import editorial as E

FIX = json.loads((Path(__file__).parent / "fixtures" / "rx1_threads_drafts.json").read_text(encoding="utf-8"))


def item(title: str, body: str, category: str = "other", lang: str = "en") -> NewsItem:
    return NewsItem(title=title, source="Test", url=f"https://e.test/{abs(hash(title))}",
                    published_at=datetime(2026, 11, 24, tzinfo=timezone.utc), raw_content=body, language=lang,
                    category=category)


# ---------------------------------------------------------------- evidence states

SONICWALL = item(
    "SonicWall Warns Gen 6 Firewalls Won't Get Security Patches, Even for Critical Flaws",
    "SonicWall has urged all customers still running Generation 6 firewalls to retire and replace them "
    "immediately and stop exposing the devices on the internet edge, citing security risks fueled by "
    "AI-assisted attacks. \"Attackers now use automation and AI to find and exploit unsupported edge devices "
    "faster than ever,\" SonicWall said.", "exploit")
CREDENTIALS = item(
    "2 млрд паролів і готові досьє на жертв лежали без захисту: що робити",
    "Майже 2 млрд логінів і паролів лежали у відкритому доступі — без пароля та шифрування. Серед них — близько "
    "400 тис. документів, які фактично є готовими досьє на конкретних людей. Ймовірно, дані зібрали "
    "інфостилери — шкідливе ПЗ, яке витягує всі логіни, що використовуються на зараженому комп’ютері.",
    "malware", "ua")


def test_sonicwall_end_of_support_is_not_an_observed_attack_or_a_compromise() -> None:
    e = EV.assess(SONICWALL)
    assert e.exploitation == "not_reported" and e.compromise == "" and e.lifecycle == "end_of_support"
    assert "exploitation_unconfirmed" in e.unknowns


def test_an_exposed_credential_set_is_not_an_observed_attack() -> None:
    """'на зараженому комп'ютері' describes how infostealers work; 'заражено' must be its own word."""
    assert EV.assess(CREDENTIALS).exploitation == "not_reported"


@pytest.mark.parametrize("title,body,expected", [
    # still observed: attacks on this story's own target
    ("Hackers exploit SonicWall SSL VPN flaw in ransomware attacks", "Attackers used the flaw to breach networks.",
     "confirmed"),
    ("Hackers use fake CAPTCHA pages to push stealers", "Threat actors targeted users in Europe.", "attacks_observed"),
    ("Комп'ютери заражено шкідливим ПЗ", "Зловмисники атакували мережу компанії.", "attacks_observed"),
])
def test_specific_attacks_are_still_observed(title: str, body: str, expected: str) -> None:
    assert EV.assess(item(title, body, "malware")).exploitation == expected


def test_data_exposure_is_still_confirmed_where_data_was_exposed() -> None:
    e = EV.assess(item("Vendor breach exposes Chase customer info",
                       "Customer names and account numbers were exposed in the vendor's breach.", "breach"))
    assert e.compromise == "confirmed"


def test_end_of_support_is_read_only_from_end_of_support_wording() -> None:
    assert EV.assess(item("F5 releases emergency patches for critical BIG-IP RCE flaws",
                          "F5 urged customers to install the patches.", "vulnerability")).lifecycle == ""
    assert EV.assess(item("Microsoft: Exchange 2016 reaches end of support", "Retire and replace the servers.",
                          "vulnerability")).lifecycle == "end_of_support"


def test_lifecycle_is_in_the_api_evidence_payload() -> None:
    assert EV.assess(SONICWALL).to_dict()["lifecycle"] == "end_of_support"


# ---------------------------------------------------------------- category: data extortion is not ransomware

@pytest.mark.parametrize("title,body,expected", [
    ("New Inception extortion gang launches large-scale vishing campaign",
     "A newly formed data extortion group named 'Inception' has been linked to a large-scale campaign that "
     "targets single sign-on (SSO) credentials of multiple global brands and firms.", "phishing"),
    ("Com-Affiliated Hackers Hijack Cloud Accounts via Vishing for Data Theft and Extortion",
     "Unit 42 has responded to numerous waves of vishing attacks that have led to data theft and extortion attempts.",
     "phishing"),
    ("LockBit ransomware hits hospital", "The ransomware encrypted servers.", "ransomware"),
    ("Double extortion attack on retailer", "Attackers stole data and encrypted systems: double extortion.",
     "ransomware"),
    ("Нацполіція та ФБР викрили хакерів", "Угруповання за допомогою програм-вимагачів блокувало роботу підприємств.",
     "ransomware"),
])
def test_ransomware_needs_ransomware(title: str, body: str, expected: str) -> None:
    assert classify(f"{title}\n{body}")[0] == expected


# ---------------------------------------------------------------- one event, one place

def test_event_peers_link_two_outlets_on_one_event_and_keep_developments_apart() -> None:
    from cyberalertx.api.app import _annotate_event_peers
    a = item("Hackers now exploit critical Drupal RCE flaw to hijack sites",
             "The Drupal security team has confirmed that a critical vulnerability that lets attackers hijack "
             "unpatched sites has been actively exploited since at least Thursday.", "exploit")
    b = item("Drupal Fail2Install Exploit Details Emerge as Critical RCE Flaw Faces Active Exploitation",
             "CISA added a critical flaw impacting Drupal to its KEV catalog. The vulnerability, tracked as "
             "CVE-2026-132165 aka Fail2Install, is a case of remote code execution impacting Drupal core.", "exploit")
    c = item("Hex.pm registry servers compromised through RCE flaw", "An attacker ran commands on six servers.",
             "exploit")
    b.published_at = datetime(2026, 11, 25, 9, tzinfo=timezone.utc)

    def payload(it: NewsItem, source: str) -> dict[str, Any]:
        return {"id": it.fingerprint, "source": source, "published_at": it.published_at.isoformat(),
                "translations": {"en": {"title": it.title}}}
    rendered = [payload(a, "BleepingComputer"), payload(b, "The Hacker News"), payload(c, "The Hacker News")]
    _annotate_event_peers(rendered, {i.fingerprint: i for i in (a, b, c)})
    peers = {p["source"] + ":" + p["id"][:4]: [x["source"] for x in p["event_peers"]] for p in rendered}
    assert rendered[0]["event_peers"][0]["id"] == b.fingerprint
    assert rendered[1]["event_peers"][0]["id"] == a.fingerprint
    assert rendered[2]["event_peers"] == [], peers


def test_a_later_development_is_not_a_peer() -> None:
    from cyberalertx.api.app import _annotate_event_peers
    a = item("Critical Widget flaw CVE-2026-1111 disclosed", "Researchers disclosed CVE-2026-1111 in Widget.",
             "vulnerability")
    b = item("Widget flaw CVE-2026-1111 now exploited in attacks",
             "Attackers are actively exploiting CVE-2026-1111 in Widget.", "exploit")
    b.published_at = datetime(2026, 11, 25, tzinfo=timezone.utc)
    rendered = [{"id": i.fingerprint, "source": "S", "published_at": i.published_at.isoformat(),
                 "translations": {"en": {"title": i.title}}} for i in (a, b)]
    _annotate_event_peers(rendered, {i.fingerprint: i for i in (a, b)})
    assert rendered[0]["event_peers"] == [] and rendered[1]["event_peers"] == []


# ---------------------------------------------------------------- Threads: the real drafts behind the new gates

def _review(name: str, **draft_changes: Any) -> E.Review:
    f = FIX[name]
    ev = E.Evidence(**{**f["evidence"], "edition_titles": tuple(f["evidence"]["edition_titles"])})
    d = json.loads(json.dumps(f["draft"]))
    for path, value in draft_changes.items():
        loc, part = path.split("__")
        d[loc][part] = value
    return E.check(E.DraftResponse.model_validate(d), ev)


def test_inception_every_app_claim_is_refused() -> None:
    r = _review("inception")
    assert any("absolute claim 'every app'" in p for p in r.problems["integrity"])
    assert any("всіх підключених застосунків" in p for p in r.problems["integrity"])
    assert not r.publishable


def test_inception_without_the_absolute_claim_passes_that_gate() -> None:
    r = _review("inception",
                en__why="A single convincing call can give access to apps connected to that login, not just one account.",
                ua__why="Один переконливий дзвінок може дати доступ до застосунків, підключених до цього входу, а не лише до одного акаунта.")
    assert not any("absolute claim" in p for p in r.problems["integrity"])


def test_credentials_post_cannot_make_documents_sound_like_logins() -> None:
    r = _review("credentials")
    assert any("ua: 'what' opens with a pronoun" in p for p in r.problems["form"])
    fixed = _review("credentials",
                    ua__what="У відкритому доступі без пароля та шифрування лежали майже 2 млрд логінів і паролів, "
                             "а також ці документи. Ймовірно, дані зібрали інфостилери.",
                    en__what="Nearly 2 billion logins and passwords sat openly online without a password or "
                             "encryption, along with those documents. Infostealers likely collected the data.")
    assert not any("opens with a pronoun" in p for p in fixed.problems["form"])


def test_advice_that_repeats_what_happened_is_refused() -> None:
    assert any("advice repeats" in p for p in _review("f5").problems["form"])


@pytest.mark.parametrize("name", ["drupal", "kev", "rackspace"])
def test_strong_published_posts_still_pass_every_gate(name: str) -> None:
    r = _review(name)
    assert r.publishable, r.flat()


def test_naming_the_thing_again_is_not_a_dangling_pronoun() -> None:
    r = _review("kev")                         # UA 'what' opens "Ця вразливість ..."
    assert not any("opens with a pronoun" in p for p in r.problems["form"])


def test_the_writer_is_told_the_new_rules_and_natural_ukrainian() -> None:
    assert "every app" in E.SYSTEM and "угруповання вимагачів даних" in E.SYSTEM and "never" in E.SYSTEM
    assert "documents are not logins" in E.SYSTEM


def test_a_stored_draft_failing_a_new_gate_is_rewritten_once_not_frozen(tmp_path: Path) -> None:
    """The checks version changed, so a stored draft that now fails is rewritten (not a frozen verdict)."""
    from tests.test_threads_editorial import FakeLLM, GOOD, ev
    store = E.DraftStore(tmp_path / "d.json")
    bad = json.loads(json.dumps(GOOD))
    bad["en"]["why"] = "It means every app that loads the script is exposed."
    old = E.write(ev(), FakeLLM(bad))
    store.put(old)
    data = store._read()
    data["a1"]["checks"] = "2026-11-19.4"                  # stored under the previous checks
    store.path.write_text(json.dumps(data))
    llm = FakeLLM(GOOD)
    resp, review = E.Editorial(store, provider_factory=lambda: llm, items=lambda fp: None).draft(ev())
    assert review.publishable and len(llm.prompts) == 1
