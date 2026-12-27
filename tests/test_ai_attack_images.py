"""The picture says what the source says, once (27 Dec 2026, O112).

"Orlando Health confirms AI-powered ARTEX cyberattack" was published with an
office block, "AI PENTEST TOOL", and under it "AI pentest tool used to break
into corporate networks". The source mentions neither a pentest tool nor
corporate networks; it says a hospital system had to take its IT offline. Any
headline with "AI-powered attack" in it got the same picture (DoorDash, DEUTZ,
Ivanti, the American Bar Association, two weekly recaps).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from cyberalertx.media.v4 import brief as B
from cyberalertx.media.v4.consistency import check_brief, repeats
from cyberalertx.media.v4.render import render_doc
from tests.test_editorial_v4 import story

ORLANDO = ("Orlando Health confirms AI-powered ARTEX cyberattack",
           "Florida healthcare system Orlando Health has confirmed that it's recent disruptions were caused by an ARTEX "
           "AI-powered cyberattack that forced the organization to take IT systems offline.")
IVANTI = ("Ivanti shuts down ITSM cloud services after AI-driven cyberattack",
          "Ivanti suspended all IT Service Management (ITSM) cloud environments on Monday to respond to an AI-powered "
          "cyberattack.")
ABA = ("American Bar Association battles AI-powered cyberattack",
       "The American Bar Association (ABA) has taken its website offline in response to what it describes as AI-powered "
       "malicious activity.")
DOORDASH = ("DoorDash discloses data breach caused by AI-powered cyberattack",
            "DoorDash is notifying users of a data breach after threat actors used automated AI tools to breach the "
            "company's systems and steal customer information.")
DEUTZ = ("AI-powered attack hijacked DEUTZ SerDia updates to push infostealer",
         "Hundreds of organizations have been affected by a supply-chain attack that compromised the update "
         "infrastructure for SerDia and delivered information-stealing malware.")
HACK_BACK = ("ArtexPot honeypot exploits ARTEX AI flaws to hack back attackers",
             "An open-source honeypot called ArtexPot turns the tables on the ARTEX AI pentesting framework by exploiting "
             'a flaw in the platform to "hack back" and compromise the attacker\'s environment.')
CAIRN = ("Hackers use autonomous AI tool Cairn to find zero-day, take over server",
         "Threat actors used the open-source AI penetration-testing framework Cairn to find a previously unknown "
         "vulnerability in a medical imaging application.")
CIA = ("Хакери зламали систему розвідки ЦРУ за допомогою китайського ШІ-інструменту",
       "Хакери проникли в систему, якою користуються ЦРУ та ще щонайменше дві американські розвідслужби.")
FBI = ("FBI warns attackers use ARTEX AI pentest tool to break into corporate networks",
       "The FBI warned that attackers use ARTEX, an AI-powered penetration testing framework, to break into corporate "
       "networks.")
RECAP = ("⚡ Recap: Microsoft IIS 0-Day, iPhone Spyware, Crypto Wallet Implants, Fake AI Tools and More",
         "A lot of security advice boils down to checking who sent you something.")


def drawn(case: tuple[str, str], cat: str = "other") -> tuple[B.EditorialBrief, list[str], list[str]]:
    b = B.build(story(*case, key="s:t", category=cat))
    ua = b.for_locale("ua")
    en_labels, ua_labels = render_doc(b).labels, render_doc(ua).labels
    assert check_brief(b, en_labels) == []
    assert check_brief(ua, ua_labels) == []
    return b, en_labels, ua_labels


@pytest.mark.parametrize("case,labels,ua,shows", [
    (ORLANDO, ["AI-POWERED ATTACK: ARTEX", "Orlando", "Health", "SYSTEMS OFFLINE"],
     ["АТАКА З ВИКОРИСТАННЯМ ШІ: ARTEX", "Orlando", "Health", "СИСТЕМИ ВИМКНЕНО"], "a hospital"),
    (IVANTI, ["AI-POWERED ATTACK", "Ivanti", "CLOUD SERVICES SUSPENDED"],
     ["АТАКА З ВИКОРИСТАННЯМ ШІ", "Ivanti", "ХМАРНІ СЕРВІСИ ЗУПИНЕНО"], "an unlit cloud"),
    (ABA, ["AI-POWERED ATTACK", "American Bar", "Association", "WEBSITE OFFLINE"],
     ["АТАКА З ВИКОРИСТАННЯМ ШІ", "American Bar", "Association", "САЙТ НЕ ПРАЦЮЄ"], "a blank browser window"),
])
def test_a_named_victim_offline_is_the_picture(case: tuple[str, str], labels: list[str], ua: list[str], shows: str) -> None:
    b, en_labels, ua_labels = drawn(case)
    assert b.scene == "ai_attack_outage"
    assert en_labels == labels and ua_labels == ua
    alt = B.alt_text(b)["en"]
    assert shows in alt
    for unsaid in ("pentest", "corporate", "network"):
        assert unsaid not in alt.lower() and unsaid not in " ".join(en_labels).lower()


@pytest.mark.parametrize("case,cat,scene", [
    (DOORDASH, "breach", "breach_notice"), (DEUTZ, "malware", "malware_campaign"), (RECAP, "vulnerability", "weekly_recap"),
])
def test_an_ai_powered_attack_alone_is_not_a_pentest_tool(case: tuple[str, str], cat: str, scene: str) -> None:
    b, labels, _ = drawn(case, cat)
    assert b.scene == scene
    assert not any("PENTEST" in x.upper() for x in labels)


@pytest.mark.parametrize("title,body", [
    ("OpenAI надасть Україні безплатний доступ до ШІ-інструментів для кіберзахисту", "Компанія надасть доступ до моделей."),
    ("Fake AI tool spreads malware through search ads", "A fake AI tool installs a stealer."),
    ("CISA warns of hackers using AI tools to target federal agencies", "The agency published guidance."),
])
def test_other_mentions_of_ai_tools_are_not_an_attack_tool_story(title: str, body: str) -> None:
    assert B.build(story(title, body, key="s:t", category="other")).scene != "ai_offensive_tool"


@pytest.mark.parametrize("title,body", [
    # one download server, not the company
    ("Fortra Revokes All Current Cobalt Strike License Keys After Reported AI-Driven Cyberattack",
     'Fortra has taken the Cobalt Strike download server offline and revoked all license keys after what it described as '
     'an "AI-driven cybersecurity event."'),
    ("Fortra revokes all Cobalt Strike license keys after AI-driven cyberattack",
     "Fortra has taken the Cobalt Strike download server offline and revoked all license keys."),
    # one portal, restored two days later, and a breach
    ("Canada says AI-driven attack breached its export permit system",
     "Canada's federal government took its New Export Controls Online (NEXCOL) system offline after hackers breached it "
     "using AI-powered tools."),
    ("Canada confirms AI-driven attack on its export permit system",
     "Canada's federal government took its New Export Controls Online (NEXCOL) system offline."),
])
def test_one_server_or_portal_is_not_the_whole_organisation(title: str, body: str) -> None:
    b, labels, _ = drawn((title, body))
    assert b.scene != "ai_attack_outage"
    assert not any("OFFLINE" in x.upper() for x in labels)


def test_hackers_as_the_subject_are_not_the_victim() -> None:
    b = B.build(story("Hackers Breach Alert System Using AI-Assisted Attack", "The systems were taken offline.", key="s:t",
                      category="other"))
    assert b.scene != "ai_attack_outage"


@pytest.mark.parametrize("case,want,never", [
    (HACK_BACK, ["ARTEX", "AI PENTEST TOOL", "can be hacked back", "by its targets"], "used to break into"),
    (CAIRN, ["PENTEST", "CAIRN", "AI PENTEST TOOL", "used in", "real attacks"], "corporate networks"),
    (CIA, ["AI TOOL", "used in", "real attacks"], "AI PENTEST TOOL"),
    (FBI, ["PENTEST", "ARTEX", "FBI WARNING", "AI pentest tool", "used to break into", "corporate networks"],
     "AI PENTEST TOOL"),
])
def test_the_tool_scene_says_only_what_the_source_says(case: tuple[str, str], want: list[str], never: str) -> None:
    b, labels, _ = drawn(case)
    assert b.scene == "ai_offensive_tool"
    assert labels == want and never not in labels


def test_a_recap_shows_the_items_of_its_own_headline() -> None:
    _, labels, ua = drawn(RECAP, "vulnerability")
    assert labels == ["Microsoft IIS", "0-DAY", "iPhone", "MALWARE"]
    assert ua == ["Microsoft IIS", "0-DAY", "iPhone", "ШКІДЛИВЕ ПЗ"]


@pytest.mark.parametrize("head,want", [
    ("⚡ Weekly Recap: 1Password Breach, iPhone Attacks, Drupal Exploits, and the Encryption Backdoor Battle",
     ["1Password", "BREACH", "iPhone", "EXPLOITED", "Drupal", "EXPLOITED"]),
    ("ThreatsDay Bulletin: Claude Security Plugin, Azure Priv-Esc, Kali365 MFA Bypass, FIFA Scams +15 More",
     ["Azure", "FLAW", "Kali365", "FLAW", "FIFA", "PHISHING"]),
    ("⚡ Weekly Recap: WordPress RCE, SonicWall 0-Days, AI Service Attacks, SharePoint 0-Day and More",
     ["WordPress", "FLAW", "SonicWall", "0-DAY", "SharePoint", "0-DAY"]),
    ("ThreatsDay: Signal Tip Line Hijack, Malicious AI Model Repo, 83-Country Botnet, Redis Hack and 17 More Stories",
     ["Signal", "TAKEOVER", "Redis", "BREACH"]),
    ("ThreatsDay: AI Search Poisoning, AI Coding Tool Leaking Repos, One-Click Code Execution and 13 More Stories",
     ["Server", "Browser", "OS", "Password"]),
])
def test_recap_headlines(head: str, want: list[str]) -> None:
    b, labels, _ = drawn((head, "The week in security."))
    assert b.scene == "weekly_recap" and labels == want


@pytest.mark.parametrize("title,body,cat", [
    ("VS Code zero-day lets hackers steal GitHub tokens in one click", "A flaw in the extension host.", "vulnerability"),
    ("Перший вирок за стрімінгове шахрайство: автор пісень отримав вирок суду", "Суд ухвалив рішення.", "fraud"),
    ("How I taught a fly to detect vishing emails", "An experiment.", "phishing"),
    ("Your Critical Vulnerabilities Might Not Be Your Biggest Risk", "Critical flaws need context.", "vulnerability"),
])
def test_headings_are_not_repeated_by_their_kicker(title: str, body: str, cat: str) -> None:
    b, labels, ua = drawn((title, body), cat)
    assert repeats(b.scene, labels) == [] and repeats(b.scene, ua) == []


def test_the_repeat_check_catches_the_published_mistake() -> None:
    assert repeats("ai_offensive_tool", ["PENTEST", "ARTEX", "AI PENTEST TOOL", "AI pentest tool", "used to break into"])
    assert repeats("dossier", ["ШАХРАЙСТВО", "Шахрайство"])
    assert repeats("police_takedown", ["SEIZED"] * 17) == []                      # tape repeats its word
    assert repeats("vuln_advisory", ["CVE-2026-1", "added", "CVE-2026-2", "added"]) == []
    assert repeats("ai_offensive_tool", ["AI PENTEST TOOL", "used in", "real attacks"]) == []


@pytest.mark.parametrize("title,name", [
    ("AI-powered attack hijacked DEUTZ SerDia updates to push infostealer", ""),
    ("Hackers hijack AOMEI update servers to secretly spread malware", ""),
    ("Hackers breach TrueConf to trojanize client installers with backdoors", ""),
    ("Hackers Exploit Critical FortiWeb Flaw to Plant Admin Backdoors that Survive Patching", ""),
    ("Spark RAT Targets Cambodia, Abuses Vulnerable OPSWAT Driver to Disable Security Tools", "Spark"),
    ("Hackers flood GitHub with fake Windows apps to spread infostealers", ""),
    ("Popular WordPress SEO Plugin Rank Math PRO Hijacked to Deliver Self-Restoring Backdoor", ""),
    # the malware itself keeps its name
    ("Windows Phone Link Exploited by CloudZ RAT to Steal Credentials and OTPs", "CloudZ"),
    ("Jade Sleet Linked to Indian IT Provider Breach With FLATROOF and ROOFDECK Backdoors", "FLATROOF"),
    ("Over 116,000 Minecraft systems infected in WeedHack malware campaign", "WeedHack"),
    ("Hackers Use New ROMULUS ClickFix Platform to Deliver LegionLoader and Other Malware", "ROMULUS"),
])
def test_an_abused_product_is_not_drawn_as_the_malware(title: str, name: str) -> None:
    from types import SimpleNamespace

    from cyberalertx.media.v4.scenes.malware_campaign import _family
    assert _family(SimpleNamespace(headline=title)) == name      # type: ignore[arg-type]


def test_hijacked_updates_name_the_product_they_belong_to() -> None:
    b, en, ua = drawn(DEUTZ, "malware")
    assert en == ["hijacked updates", "DEUTZ SerDia", "steals data"]
    assert ua == ["підмінені оновлення", "DEUTZ SerDia", "крадіжка даних"]
    assert "'hijacked updates' of 'DEUTZ SerDia'" in B.alt_text(b)["en"]


@pytest.mark.parametrize("locale", ["en", "ua"])
def test_a_long_title_ends_before_the_labels(locale: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """"Malware campaign" ran under the "backdoor" label."""
    from cyberalertx.media.v4 import type as T
    from cyberalertx.media.v4.kit import Doc
    from cyberalertx.media.v4.scenes import malware_campaign as M
    title_ends: list[float] = []
    label_starts: list[float] = []
    text, pill = Doc.text, M.pill

    def rec_text(self: Doc, s: str, x: float, y: float, size: float, *a: object, **k: object) -> float:
        if (x, y) == (90, 820):
            title_ends.append(x + T.measure(T.supported(s, "display"), size, "display"))
        return text(self, s, x, y, size, *a, **k)            # type: ignore[arg-type]

    def rec_pill(doc: Doc, x: float, y: float, label: str, **k: object) -> object:
        if y > 700:
            label_starts.append(x)
        return pill(doc, x, y, label, **k)                   # type: ignore[arg-type]
    monkeypatch.setattr(Doc, "text", rec_text)
    monkeypatch.setattr(M, "pill", rec_pill)
    b = B.build(story("Hackers Exploit Critical FortiWeb Flaw to Plant Admin Backdoors that Survive Patching",
                      "Attackers install backdoor accounts on FortiWeb appliances.", key="s:t", category="malware"))
    assert b.scene == "malware_campaign"
    render_doc(b.for_locale(locale) if locale != "en" else b)
    assert label_starts and title_ends and title_ends[-1] < min(label_starts)


def test_a_government_department_is_one_name() -> None:
    title = "Hackers Breach U.S. Justice Department Emergency Alert System Using AI-Assisted Attack Tools"
    b, labels, _ = drawn((title, "Hackers broke into a U.S. Justice Department system used to send emergency alerts to "
                                 "federal personnel. The department has taken the system offline."), "breach")
    assert "Justice Department" in labels and not {"U.S", "Justice  /  Department"} & set(labels)


def test_a_forced_redraw_replaces_both_languages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The drawing code changed, the story's facts did not: 27 Ukrainian copies
    were kept as "current" in the rehearsal of this redraw (27 Dec 2026)."""
    from cyberalertx.media import engine
    from cyberalertx.media.assets import MediaStore
    from tests.test_media import NOW, critical_story, fake_intel

    st = critical_story("s:a")
    fake_intel(monkeypatch, [st])
    store = MediaStore(tmp_path / "media")
    engine.run([st.anchor], store=store, now=NOW)
    for aid in ("illus:s:a", "illus:s:a:ua"):       # pretend an older drawing is stored
        a = store.get(aid)
        assert a is not None and a.status == "validated"
        a.storage_key = "0" * 64 + ".svg"
        store.put(a)
    engine.run([st.anchor], store=store, now=NOW, only=frozenset({"s:a"}), force=frozenset({"s:a"}))
    for aid in ("illus:s:a", "illus:s:a:ua"):
        a = store.get(aid)
        assert a is not None and a.status == "validated"
        assert not a.storage_key.startswith("0000") and a.previous_storage_keys[0].startswith("0000"), aid
