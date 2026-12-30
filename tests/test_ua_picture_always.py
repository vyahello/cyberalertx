"""The Ukrainian edition always has a picture, and no picture prints over itself (O113, 30 Dec 2026).

* The top story of /ua (ByteDance UI-TARS) showed the "no picture" icon: a second
  article redrew it as a scene with no Ukrainian words, and its Ukrainian picture was
  withdrawn. 47 of 663 stories had none.
* On the Binance story "ХАКЕРИ" was printed over "6,95 млрд дол.".
* Amounts were cut ("$220 тисяч" became "$220"), and some scenes were chosen for
  stories they do not show (a USB worm for a worm in npm).
"""
from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from cyberalertx.media import engine
from cyberalertx.media.assets import MediaStore
from cyberalertx.media.v4 import brief as B
from cyberalertx.media.v4 import labels as L
from cyberalertx.media.v4.consistency import check_brief, layout
from cyberalertx.media.v4.kit import PALETTES, Doc
from cyberalertx.media.v4.render import render_doc
from cyberalertx.media.v4.scenes import dossier as D
from tests.test_editorial_v4 import _brief_for, story

SCENES = [s.id for s in B.CATALOGUE] + ["dossier", "hpc_drawn"]
FACTS: dict[str, dict[str, Any]] = {
    "none": {},
    "one": {"cves": ["CVE-2026-1111"], "money": "$6.95B", "people": "1", "flaws": "1", "years": "1", "days": "1"},
    "many": {"cves": ["CVE-2026-141110", "CVE-2026-2"], "money": "$232,500", "money_plus": True, "people": "1.35M",
             "accounts": "16,700,000", "accounts_approx": True, "flaws": "17", "flaws_plus": True, "years": "27",
             "days": "90", "videos": "3"},
}


# ---------------------------------------------------------------- a picture for every scene

def test_every_scene_has_ukrainian_words() -> None:
    assert set(SCENES) - L.LOCALIZED_SCENES == set()


@pytest.mark.parametrize("status", ["exploited", "not_reported"])
@pytest.mark.parametrize("facts", sorted(FACTS))
@pytest.mark.parametrize("scene", SCENES)
def test_every_scene_reads_ukrainian_and_keeps_its_texts_apart(scene: str, facts: str, status: str) -> None:
    words = "customer data token phishing kit root takedown years crash nginx redis esxi vmware build vcenter cloud"
    b = replace(_brief_for(scene, facts=FACTS[facts], entities=("Widget", "Acme"), status=status), text=words)
    for locale in ("en", "ua"):
        one = b.for_locale(locale)
        doc = render_doc(one)
        assert layout(doc, scene) == [], locale
        assert check_brief(one, doc.labels) == []
    drawn = render_doc(b.for_locale("ua")).labels
    assert L.english_words(drawn, [*b.entities, "checkout", "actions/checkout"]) == []


# ---------------------------------------------------------------- the engine never leaves a gap

def _run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, st: Any, **kw: Any) -> tuple[MediaStore, Any]:
    from tests.test_media import NOW, fake_intel
    fake_intel(monkeypatch, [st])
    store = MediaStore(tmp_path / "media")
    return store, engine.run([st.anchor], store=store, now=NOW, **kw)


@pytest.mark.parametrize("gone", ["missing", "superseded"])
def test_the_hourly_run_draws_a_missing_ukrainian_picture(gone: str, monkeypatch: pytest.MonkeyPatch,
                                                          tmp_path: Path) -> None:
    from tests.test_media import critical_story
    st = critical_story("s:one")
    store, first = _run(monkeypatch, tmp_path, st)
    assert first.generated == ["s:one"] and first.localized == []
    twin, en = store.get("illus:s:one:ua"), store.get("illus:s:one")
    assert twin is not None and en is not None and twin.status == "validated"
    if gone == "missing":
        kept = [a for a in store.all() if a.asset_id != twin.asset_id]
        store = MediaStore(tmp_path / "other")
        store.files.mkdir(parents=True, exist_ok=True)
        store.put_many(kept)
    else:
        twin.status = "superseded"
        store.put(twin)
    from tests.test_media import NOW
    again = engine.run([st.anchor], store=store, now=NOW)
    healed = store.get("illus:s:one:ua")
    assert again.generated == [] and again.localized == ["s:one"]
    assert healed is not None and healed.status == "validated" and healed.members == en.members
    assert engine.run([st.anchor], store=store, now=NOW).localized == []           # once


def test_the_ukrainian_picture_follows_the_storys_articles(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Eight live articles had a picture nobody saw: it no longer listed them."""
    from tests.test_media import NOW, critical_story
    st = critical_story("s:one")
    store, _ = _run(monkeypatch, tmp_path, st)
    twin = store.get("illus:s:one:ua")
    assert twin is not None and twin.members
    file, twin.members = twin.storage_key, []
    store.put(twin)
    assert engine.run([st.anchor], store=store, now=NOW).localized == []
    twin = store.get("illus:s:one:ua")
    assert twin is not None and twin.members == [st.anchor.fingerprint] and twin.storage_key == file


def test_a_scene_that_fails_in_ukrainian_becomes_the_cover(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from tests.test_media import critical_story
    real = engine.render_plan

    def broken(plan: Any) -> bytes:
        if plan.brief.locale == "ua" and plan.brief.scene != "dossier":
            raise L.MissingLabel("a new word")
        return real(plan)
    monkeypatch.setattr(engine, "render_plan", broken)
    store, res = _run(monkeypatch, tmp_path, critical_story("s:one"))
    twin = store.get("illus:s:one:ua")
    assert res.failed == [] and twin is not None and twin.status == "validated"
    assert "редакційна обкладинка" in twin.alt_text["ua"]


def test_a_ukrainian_picture_that_cannot_be_redrawn_stays(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from tests.test_media import NOW, critical_story
    st = critical_story("s:one")
    store, _ = _run(monkeypatch, tmp_path, st)
    monkeypatch.setattr(engine, "localize_variant", lambda *a, **k: "failed: OSError: disk full")
    res = engine.run([st.anchor], store=store, now=NOW, force=frozenset({"s:one"}))
    twin = store.get("illus:s:one:ua")
    assert [f["locale"] for f in res.failed] == ["ua"] and twin is not None and twin.status == "validated"


# ---------------------------------------------------------------- texts never print over each other

@pytest.mark.parametrize("draw", [D._poster, D._band, D._split])
@pytest.mark.parametrize("status", ["", "КОМПРОМЕТАЦІЮ ПІДТВЕРДЖЕНО"])
@pytest.mark.parametrize("rest", [[], ["Hostile Harbor", "Microsoft Exchange Online"]])
@pytest.mark.parametrize("fig", [("", ""), ("6,95 млрд дол.", ""), ("$6.95B", ""), ("~16 700 000+", "акаунтів"),
                                 ("232 500 дол.", ""), ("365", "облікових записів")])
@pytest.mark.parametrize("lead", ["ХАКЕРИ", "AI", "Samsung Galaxy S26", "Demon Cookies", "Противага"])
def test_no_cover_prints_its_figure_over_its_name(lead: str, fig: tuple[str, str], rest: list[str], status: str,
                                                  draw: Any) -> None:
    look = D._LOOKS["breach"]
    for seed in range(3):
        doc = Doc(PALETTES["midnight"], locale="ua")
        draw(doc, replace(look, word="ЗЛАМ"), lead, rest, status, fig, random.Random(seed))
        assert layout(doc) == []


def test_the_layout_check_sees_through_rotation() -> None:
    doc = Doc(PALETTES["midnight"])
    doc.text("HACKERS", 100, 300, 120, "#fff", "display")
    with doc.g(transform="rotate(-3 800 450)"):
        doc.text("$6.95B", 300, 300, 120, "#fff", "display")
    doc.text("far", 100, 700, 40, "#fff", "ui")
    doc.text("edge", 1580, 700, 40, "#fff", "ui")
    assert layout(doc) == ["'HACKERS' is drawn over '$6.95B'", "'edge' leaves the frame"]
    tilted = Doc(PALETTES["midnight"])                       # two lines of one tilted sign: boxes meet, texts do not
    with tilted.g(transform="translate(100 0) rotate(-30 400 450)"):
        tilted.text("one long line of text", 100, 440, 40, "#fff", "ui")
        tilted.text("another long line", 100, 500, 40, "#fff", "ui")
    assert layout(tilted) == []


# ---------------------------------------------------------------- figures are the source's

@pytest.mark.parametrize("text,money", [
    ("хакери вкрали криптовалюту на $220 тисяч", "$220K"),
    ("вкрав з криптопулів $770 000", "$770,000"),
    ("викрали рекордні $6,95 млрд у криптоактивах", "$6.95B"),
    ("Bitget confirms $387.5 million theft", "$387.5M"),
    ("a loss of $1,234,567 in March", "$1,234,567"),
    ("paid $5 more than planned", "$5"),
    ("fraud worth $100 by May", "$100"),
    ("raised $2.5bn", "$2.5B"),
    ("$40-million heist", "$40M"),
])
def test_an_amount_keeps_its_scale(text: str, money: str) -> None:
    assert B.extract_facts(text, "", "")["money"] == money


def test_a_number_in_a_products_name_is_not_a_count() -> None:
    assert "accounts" not in B.extract_facts("Kit takes over Microsoft 365 accounts", "", "")
    assert B.extract_facts("Phishing kit hijacks 2,800 Microsoft 365 accounts", "", "")["accounts"] == "2,800"
    assert "people" not in B.extract_facts("Bug hits Windows 11 users", "", "")


def test_thousands_read_ukrainian() -> None:
    assert L.figure("$220K", "ua") == "220\u00a0тис.\u00a0дол."


# ---------------------------------------------------------------- the picture is about the story

@pytest.mark.parametrize("title,body,never", [
    ("Hackers exploit critical RCE flaw in ByteDance AI agent UI-TARS", "The AI agent has no patch.",
     "patch_to_exploit"),
    ("CISA orders feds to prioritize patching Langflow auth bypass flaw", "Langflow builds AI agents.",
     "patch_to_exploit"),
    ("Miasma Worm Hits 73 Microsoft GitHub Repositories in Major Supply Chain Attack", "The npm worm spreads.",
     "usb_worm"),
    ("Webworm Suspected of Modifying SoftEther VPN", "The Webworm group hides its access.", "usb_worm"),
    ("Google releases Gemini 4 Argon with one million output tokens", "The model costs more per token.",
     "session_theft"),
    ("Hackers exploit critical JFrog Artifactory flaw to forge admin tokens", "Admin tokens were minted.",
     "session_theft"),
    ("Japan's largest taxi operator shuts systems after cyberattack", "The operator took systems offline.",
     "telecom"),
    ("HaloPSA urges self-hosted users to go offline amid zero-day attacks", "The SaaS version is patched.",
     "selfhosted_saas"),
    ("New CrashStealer malware poses as Apple crash reporting tool", "It steals passwords.", "kernel_dos"),
    ("Snowflake GitHub Actions Flaw Lets Crafted Issues Trigger Command Injection", "A workflow file ran input.",
     "ci_pinning"),
    ("Hackers Backdoor Nextcloud Servers Through Critical Flaw in Collabora", "A backdoor was installed.",
     "espionage_backdoor"),
    ("NSA Urges Immediate Post-Quantum Migration After Undisclosed AI Cryptography Discoveries",
     "AI companies privately disclosed discoveries that affect cryptographic code.", "ai_code_audit"),
    ("Microsoft Patches CVSS 10.0 Azure AI Foundry Flaw", "The flaw allowed privilege escalation.", "ai_code_audit"),
    ("OpenClaw AI agent found falling for phishing attacks", "The agent ran code and spilled data.", "ai_code_audit"),
])
def test_a_scene_is_not_chosen_for_a_story_it_does_not_show(title: str, body: str, never: str) -> None:
    assert B.build(story(title, body)).scene != never


@pytest.mark.parametrize("title,body,scene", [
    ("Північнокорейські хакери викрали рекордні $6,95 млрд у криптоактивах за 2026 рік",
     "Основна частина припала на злам Binance, біржа повідомила про крадіжку криптовалюти.", "crypto_theft"),
    ("Google Finds Hackers Using AI Agents to Build and Run Exploits From Software Patches",
     "Agents compare the patch and write an exploit.", "patch_to_exploit"),
    ("OpenAI's new GPT-6 Cyber AI finds 81 Firefox flaws, 948 Linux bugs", "The model reads source code.",
     "ai_code_audit"),
    ("USB worm spreads crypto-stealing malware via Windows shortcut files", "It copies itself to USB drives.",
     "usb_worm"),
    ("«Київстар» розширив тестування 5G на всі райони Києва", "Оператор мобільного зв'язку.", "telecom"),
])
def test_a_scene_still_shows_the_stories_it_was_made_for(title: str, body: str, scene: str) -> None:
    assert B.build(story(title, body)).scene == scene


def test_a_description_is_not_a_name() -> None:
    b = B.build(story("New Rust-Based SUOMIRAT Backdoor Deployed via ClickFix Attacks",
                      "The Rust-Based SUOMIRAT backdoor was seen in ClickFix attacks.", category="malware"))
    assert "Rust-Based" not in b.entities and "SUOMIRAT" in b.entities


@pytest.mark.parametrize("title,body,name,never", [
    ("Financial services giant Voya discloses data breach affecting advisors", "Voya said data was taken.", "Voya",
     "Financial"),
    ("Hospital operator Nutex Health says data stolen in cyberattack", "Nutex Health runs hospitals.", "Nutex",
     "Hospital"),
    ("Threat Actors Probe Gitea Docker Flaw 13 Days After Disclosure", "Attackers scan for Gitea.", "Gitea", "Threat"),
])
def test_an_ordinary_word_is_not_the_subject(title: str, body: str, name: str, never: str) -> None:
    names = B.build(story(title, body)).entities
    assert name in names and never not in names


def test_one_hacker_exploiting_a_flaw_is_exploitation() -> None:
    from cyberalertx.media.v4.scenes.vuln_advisory import exploitation
    assert exploitation("hacker exploits critical citrix netscaler flaw to obtain 94 sessions") == (True, False)
    assert exploitation("the flaw could let a hacker exploit the device") == (False, False)


def test_a_long_count_keeps_clear_of_the_product() -> None:
    """"вразливостей виправлено" ran under the drawing (from x=880) beside "21 337"."""
    b = _brief_for("vuln_advisory", facts={"flaws": "21,337"}, entities=("Anthropic",))
    b = replace(b, text="maintainers patched 21,337 flaws. fixed.", headline="Anthropic: 21,337 flaws patched")
    ends = []
    for seed in range(12):
        doc = render_doc(replace(b, seed=f"s{seed}").for_locale("ua"))
        ends += [max(x for x, _ in corners) for label, corners in doc.places if label.startswith("вразливостей")]
    assert ends and max(ends) <= 900


def test_an_industrial_advisory_names_its_product_once() -> None:
    b = replace(_brief_for("ics_controller", facts={}, entities=("Siemens SIMATIC S7-1500",)),
                headline="Siemens SIMATIC S7-1500", text="siemens simatic s7-1500. a flaw.")
    drawn = render_doc(b).labels
    assert drawn == ["SIEMENS  SECURITY ADVISORY", "SIMATIC S7-1500"]
    assert render_doc(b.for_locale("ua")).labels == ["SIEMENS  ПОПЕРЕДЖЕННЯ ПРО БЕЗПЕКУ", "SIMATIC S7-1500"]


def test_a_breach_says_customers_only_when_the_sources_do() -> None:
    said = B.build(story("Acme Bank confirms data breach", "Data of Acme Bank customers was stolen.",
                         category="breach"))
    silent = B.build(story("Acme Labs confirms data breach", "Source code was stolen from Acme Labs.",
                           category="breach"))
    assert said.scene == silent.scene == "breach_notice"
    assert "customer data" in render_doc(said).labels
    assert "exposed data" in render_doc(silent).labels and "customer data" not in render_doc(silent).labels
