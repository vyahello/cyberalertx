"""Per-edition illustrations: the UA image of a story reads Ukrainian (26 Nov 2026).

The Ukrainian Drupal article showed an image reading "Advisory", "EXPLOITED",
"CRITICAL", "+1 more". One story, one set of visual facts, one composition;
only the renderer's own words change (media/v4/labels.py). Story text (names,
CVE ids, figures) is identical in both. English images are byte-identical to
before (inputs hash unchanged, glyph table only extended). Text-free artwork
shares one file. A Ukrainian page never shows English renderer words, and since
O113 every story has a UA variant (tests/test_ua_picture_always.py).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from cyberalertx.media import engine
from cyberalertx.media.assets import MediaAsset, MediaStore, edition_illustration
from cyberalertx.media.renderer import V4, plan_for
from cyberalertx.media.renderer import render as render_plan
from cyberalertx.media.v4 import brief as B
from cyberalertx.media.v4 import labels as L
from cyberalertx.media.v4 import type as T
from cyberalertx.media.v4.consistency import check_brief
from cyberalertx.media.v4.render import render as render_v4
from cyberalertx.media.v4.render import render_doc
from tests.test_editorial_v4 import story

# (name, headline, body, category, scene)
FIXTURES = [
    ("adv_exploited", "Drupal websites under attack through critical core flaw, CISA warns",
     "Attackers are actively exploiting CVE-2026-132165, a critical vulnerability in Drupal core, CISA warns. "
     "Patches are available.", "vulnerability", "vuln_advisory"),
    ("adv_fallback", "Hackers exploit critical zero-day flaw, patch now",
     "Attackers exploit CVE-2026-55556, a critical flaw. Users are urged to patch immediately.", "vulnerability",
     "vuln_advisory"),
    ("adv_kev", "CISA Adds 10 Known Exploited Vulnerabilities to Catalog",
     "CISA has added 10 new vulnerabilities to its Known Exploited Vulnerabilities (KEV) Catalog, based on evidence of "
     "active exploitation. CVE-2026-133275 Mitel MiCollab. CVE-2023-25914 Danfoss AK-SM 800A. CVE-2026-103406 HPE "
     "Juniper. CVE-2026-133469 Vates Xen Orchestra.", "vulnerability", "vuln_advisory"),
    ("adv_patch", "Cisco fixes high-severity flaw in Expressway",
     "Cisco released security updates for CVE-2026-11111, a high-severity flaw in Cisco Expressway. Update to version "
     "15.2.", "vulnerability", "vuln_advisory"),
    ("cover_report", "Europol report: cybercrime trends in 2026",
     "Europol published its annual internet organised crime threat assessment.", "other", "dossier"),
    ("breach", "Acme Health notifies 40,000 patients of data breach",
     "Acme Health said it is notifying 40,000 people that their personal data was exposed in a breach.", "breach",
     "breach_notice"),
    ("breach_supplier", "Data breach at Irish credit unions linked to IT provider hack",
     "Data breach impacts 40 Irish credit unions in reported IT provider hack.", "breach", "breach_notice"),
    ("malware", "New KuboShell malware steals data from developers through fake sites",
     "Researchers found KuboShell, an info-stealer spread through fake download sites targeting developers.",
     "malware", "malware_campaign"),
    ("vishing", "New Inception extortion gang launches large-scale vishing campaign",
     "A newly formed data extortion group named 'Inception' has been linked to a large-scale campaign that targets "
     "single sign-on (SSO) credentials of multiple global brands and firms.", "phishing", "vishing_sso"),
    ("phish", "Phishing campaign steals Microsoft 365 passwords with fake invoices",
     "Attackers send fake invoice emails leading to a Microsoft 365 sign-in page that steals passwords.", "phishing",
     "credential_phish"),
    # the nine scenes localized in the final pass (26 Nov 2026)
    ("mfa", "Microsoft to require MFA for all Azure admin accounts",
     "Microsoft will enforce multi-factor authentication (MFA) for Azure admin sign-ins; passwords alone will no "
     "longer work.", "other", "mfa_policy"),
    ("mfa_default", "Zyxel NAS ships with default password admin:admin and no MFA",
     "Zyxel NAS devices ship with the default password admin:admin and no multi-factor authentication (MFA).",
     "vulnerability", "mfa_policy"),
    ("police_case", "Ukraine, FBI arrest ransomware gang members tied to $40M in ransoms",
     "Ukrainian authorities and the FBI arrested members of a ransomware gang that collected over $40.5 million in "
     "ransoms.", "other", "police_takedown"),
    ("police_call", "National Police and FBI expose hacker group posing as IT support in phone calls",
     "The National Police and the FBI exposed hackers who made calls posing as IT support, using an AI calling "
     "platform. Victims lost over $40.5 million.", "other", "police_takedown"),
    ("police_seize", "Police seize 6.4M stolen logins from LummaStealer servers",
     "Europol and police seized servers of the LummaStealer malware and 6.4 million stolen logins.", "malware",
     "police_takedown"),
    ("ai_tool", "FBI warns attackers use ARTEX AI pentest tool to break into corporate networks",
     "The FBI warned that attackers use ARTEX, an AI-powered penetration testing framework, to break into corporate "
     "networks.", "other", "ai_offensive_tool"),
    ("cloud", "Cloud keys leaked in Docker Hub images are stolen within seconds",
     "Researchers found AWS cloud access keys leaked in Docker Hub images are stolen within seconds of exposure.",
     "breach", "cloud_breach"),
    ("court_years", "British hacker sentenced to 6 years in prison",
     "A British member of Scattered Spider was sentenced to 6 years in prison for SIM-swapping attacks.", "other",
     "court_case"),
    ("court_upto", "Hacker extradited to US faces up to 21 years in prison",
     "The hacker was extradited and faces up to 21 years in prison if convicted.", "other", "court_case"),
    ("court_gavel", "CTO of RansomwareHelp indicted for wire fraud",
     "The CTO of RansomwareHelp was indicted and charged with wire fraud in federal court.", "other", "court_case"),
    ("creds", "Nearly 2 billion logins and passwords exposed without a password",
     "Nearly 2 billion logins and passwords sat in open access, without a password and without encryption; among them "
     "about 400 thousand documents.", "breach", "credential_exposure"),
    ("eos", "SonicWall Warns Gen 6 Firewalls Won't Get Security Patches",
     "SonicWall Gen 6 firewalls will no longer receive security patches. Customers should retire and replace them.",
     "vulnerability", "end_of_support"),
    ("recap", "ThreatsDay: Chrome 0-day exploited, hacked sites, default password flaws + 12 More Stories",
     "This week: a Chrome zero-day exploited in the wild, hacked WordPress sites, robots with default passwords.",
     "other", "weekly_recap"),
    ("dev_ext", "Stolen Anthropic API key used to publish trojanized Claude Code extension on OpenVSX marketplace",
     "A trojanized Claude Code extension appeared on the OpenVSX marketplace. Anthropic's api key was stolen and used "
     "to publish it, the key we had issued to Anthropic.", "malware", "dev_supply_chain"),
    ("hpc", "Japan takes Fugaku supercomputer offline after cyberattack",
     "RIKEN took the Fugaku supercomputer offline after a cyberattack on the machine hall systems.", "other",
     "hpc_hall"),
    # O95 (6 Dec 2026): the live stories whose UA editions had no image
    ("sites_one", "G.SKILL website hacked to distribute malware in software downloads",
     "The official website of computer accessory manufacturer G.SKILL has been hacked, and threat actors have "
     "modified software download links to distribute malware.", "malware", "compromised_sites"),
    ("ai_audit", "Google and Anthropic AI Found an 18-Year-Old UEFI Flaw That Can Bypass Secure Boot",
     "AI models at Google and Anthropic independently found a critical flaw in EDK II's network-boot code months "
     "before its October disclosure.", "vulnerability", "ai_code_audit"),
    ("telecom_ops", "Switzerland Confirms AI-Assisted Cyberattacks Breached Critical Infrastructure Operators",
     "Attackers broke into the networks of Swiss telecom operators; the operators harden the network.", "breach",
     "telecom"),
]


def build(name: str) -> B.EditorialBrief:
    _, title, body, cat, scene = next(f for f in FIXTURES if f[0] == name)
    b = B.build(story(title, body, key=f"s:{name}", category=cat))
    assert b.scene == scene, b.scene
    return b


def labels(b: B.EditorialBrief) -> list[str]:
    return render_doc(b).labels


IDS = [f[0] for f in FIXTURES]
#: Fixtures whose scene sets no type at all.
TEXT_FREE = {"ai_audit", "telecom_ops"}


# ---------------------------------------------------------------- one story, two editions

@pytest.mark.parametrize("name", IDS)
def test_both_editions_come_from_the_same_brief(name: str) -> None:
    en = build(name)
    ua = en.for_locale("ua")
    assert {k: v for k, v in en.hashable().items()} == {k: v for k, v in ua.hashable().items() if k != "locale"}
    assert ua.hashable()["locale"] == "ua" and "locale" not in en.hashable()
    assert B.inputs_hash(en) != B.inputs_hash(ua)                     # a different cache key per edition
    # same composition: the same drawing steps, in the same order (only text runs and their widths differ)
    def tags(d: Any) -> list[str]:
        return [m.group(1) for p in d.parts for m in [re.match(r"</?(\w+)", p)] if m]
    de, du = render_doc(en), render_doc(ua)
    assert tags(de) == tags(du) and len(de.labels) == len(du.labels)
    # the crop focus follows the drawn text, so a translated name may move it by a few pixels
    ef, uf = de.focus, du.focus
    assert (ef is None) == (uf is None)
    if ef is not None and uf is not None:
        assert (uf.x, uf.y, uf.w, uf.h) == pytest.approx((ef.x, ef.y, ef.w, ef.h), abs=12)


def test_the_english_image_keeps_its_inputs_hash() -> None:
    """Locale is left out of the English hash: no existing image is redrawn by this change."""
    b = build("adv_exploited")
    legacy = {k: v for k, v in b.hashable().items()}
    assert "locale" not in legacy
    assert B.inputs_hash(b) == hashlib.sha256(json.dumps(legacy, sort_keys=True, default=str).encode()).hexdigest()[:16]


# sha256[:16] of each fixture's English SVG as production (12e58d3, before per-edition
# images) draws it: localization must leave every English image byte-identical.
EN_SVG = {
    "adv_exploited": "c2101ce835f77094", "adv_fallback": "260e65f8677b7331", "adv_kev": "888819a0a5c76a64",
    "adv_patch": "fbe7ffce0bf7190c", "cover_report": "2abeeea1ccdac288", "breach": "f254db5d60ae6214",
    "breach_supplier": "c3ad38b1436edcc6", "malware": "009d7c35e02b7b6b", "vishing": "7b7d726c75f4fe91",
    "phish": "f7b89b51c948cbce",
    "mfa": "fc6695da0f2469f8", "mfa_default": "332fb0d029849c16", "police_case": "8af3cb4d9ebe874a",
    "police_call": "87164f932304e0a3", "police_seize": "7a6f797b2b780ade", "ai_tool": "3ba900cd8616cc45",
    "cloud": "a20c618e7ca14c96", "court_years": "d916bc1513aceb3b", "court_upto": "f8343edcbbf4ae33",
    "court_gavel": "a5718c864947f084", "creds": "2047e4cbc1e94227", "eos": "b1051d5a3787c68c",
    "recap": "bd44fe3162101f11", "hpc": "bd0be244b4d8ad40", "dev_ext": "ae344c4af655852c",
    # O95, drawn by release 47a6e9a (sites_one = the stored G.SKILL image, 0a4875474b68db2a…)
    "sites_one": "0a4875474b68db2a", "ai_audit": "203636beb41356d3", "telecom_ops": "27596869c69e51e7",
}


@pytest.mark.parametrize("name", IDS)
def test_the_english_svg_is_byte_identical(name: str) -> None:
    assert hashlib.sha256(render_v4(build(name)).encode()).hexdigest()[:16] == EN_SVG[name]


def test_the_drupal_image_reads_ukrainian() -> None:
    en, ua = labels(build("adv_exploited")), labels(build("adv_exploited").for_locale("ua"))
    assert en == ["Drupal", "EXPLOITED", "CRITICAL", "CVE-2026-132165"]
    assert ua == ["Drupal", "ЕКСПЛУАТАЦІЮ ПІДТВЕРДЖЕНО", "КРИТИЧНИЙ", "CVE-2026-132165"]


def test_kev_catalogue_rows_and_more_row() -> None:
    ua = labels(build("adv_kev").for_locale("ua"))
    assert "Каталог вразливостей, які вже експлуатують" in ua and "і ще 6" in ua and ua.count("додано") == 4
    assert "CISA KEV" in ua


@pytest.mark.parametrize("name", IDS)
def test_names_ids_and_numbers_are_never_translated(name: str) -> None:
    """Product, company, group and malware names, CVE ids and the source's numbers
    are drawn identically in both editions; only the renderer's words change."""
    b = build(name)
    en, ua = labels(b), labels(b.for_locale("ua"))
    names = [lab for lab in en if any(e and e in lab for e in b.entities) and lab not in L.UA] + [
        lab for lab in en if re.fullmatch(r"[A-Z][\w.+-]*(?: [A-Z0-9][\w.+-]*)*", lab) and lab not in L.UA
        and not lab.isupper()]
    def bodies(lab: str) -> bool:
        # "National Police + FBI": acting bodies; a Ukrainian body is drawn by its own Ukrainian name
        # ("Нацполіція"), a country's authorities as "Влада України"; agencies (FBI, Europol) stay as given
        return " + " in lab and all(x in L.UA or x in L.KEEP or re.fullmatch(
            r"\w+ (?:authorities|police|law enforcement|prosecutors)", x) for x in lab.split(" + "))
    for lab in names:
        if bodies(lab):
            assert all(L.tr(k, "ua") in " + ".join(ua) for k in re.findall(r"FBI|Europol|Interpol|US DOJ", lab))
            continue
        assert lab in ua, f"{lab!r} (a name) changed in the UA image"
    def cves(xs: list[str]) -> list[str]:
        return sorted(c for x in xs for c in re.findall(r"CVE-\d{4}-\d{4,7}", x))

    def nums(xs: list[str]) -> list[str]:
        return sorted(re.sub(r"[.,\u00a0]", "", n) for x in xs for n in re.findall(r"\d+(?:[.,\u00a0]\d+)*", x))
    assert cves(en) == cves(ua) and nums(en) == nums(ua)


@pytest.mark.parametrize("name", IDS)
def test_no_english_renderer_word_on_a_ukrainian_image(name: str) -> None:
    b = build(name)
    ua = labels(b.for_locale("ua"))
    assert L.english_words(ua, b.entities) == []
    assert not [lab for lab in ua if lab in L.UA], "a dictionary key was drawn untranslated"


@pytest.mark.parametrize("name", IDS)
def test_ukrainian_text_stays_inside_the_frame(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every text run of the UA image (badges, headings, captions) fits the 1600x900 frame,
    unless the same run of the English image leaves it too (barrier tape runs off the edges)."""
    real = T.text_path

    def runs_of(b: B.EditorialBrief) -> list[tuple[str, float, float]]:
        runs: list[tuple[str, float, float]] = []

        def spy(s: str, x: float, y: float, size: float, **kw: Any) -> tuple[str, float]:
            svg, w = real(s, x, y, size, **kw)
            anchor = kw.get("anchor", "start")
            x0 = x - w if anchor == "end" else x - w / 2 if anchor == "middle" else x
            runs.append((s, x0, x0 + w))
            return svg, w
        monkeypatch.setattr(T, "text_path", spy)
        render_doc(b)
        monkeypatch.setattr(T, "text_path", real)
        return runs
    b = build(name)
    en, ua = runs_of(b), runs_of(b.for_locale("ua"))
    assert len(en) == len(ua)
    for (_, e0, e1), (s, x0, x1) in zip(en, ua):
        if e0 >= -1 and e1 <= 1601:
            assert x0 >= -1 and x1 <= 1601, f"{s!r} spans {x0:.0f}..{x1:.0f}"
        else:
            assert x0 >= e0 - 1 and x1 <= max(e1, 1601) + 1, f"{s!r} spans {x0:.0f}..{x1:.0f}, more than English"


@pytest.mark.parametrize("name", IDS)
def test_the_ukrainian_alt_text_describes_the_ukrainian_image(name: str) -> None:
    ua = build(name).for_locale("ua")
    assert check_brief(ua, labels(ua)) == []
    alt = B.alt_text(ua)["ua"]
    assert "EXPLOITED" not in alt and "+6 more" not in alt
    for cve in re.findall(r"CVE-\d{4}-\d{4,7}", B.alt_text(build(name))["en"]):
        assert cve in alt                                             # identifiers as written


def test_text_free_artwork_is_identical_in_both_editions() -> None:
    b = build("phish")
    assert render_doc(b).svg() == render_doc(b.for_locale("ua")).svg()


# ---------------------------------------------------------------- approved terminology (26 Nov 2026)

def test_the_three_approved_terms() -> None:
    assert L.tr("ADVISORY", "ua") == "ПОПЕРЕДЖЕННЯ" and L.tr("Advisory", "ua") == "Попередження"
    assert L.tr("VOICE PHISHING", "ua") == "ГОЛОСОВИЙ ФІШИНГ"
    assert L.tr("SINGLE SIGN-ON", "ua") == "СИСТЕМА ЄДИНОГО ВХОДУ"
    assert L.tr("SSO", "ua") == "SSO"                                   # the acronym is never translated


def test_the_advisory_heading_reads_poperedzhennia_and_fits() -> None:
    b = build("adv_fallback")
    en, ua = labels(b), labels(b.for_locale("ua"))
    assert en[0] == "Advisory" and ua[0] == "Попередження"
    assert not any("Бюлетень" in x or "БЮЛЕТЕНЬ" == x for x in ua)
    assert ua[1:] == ["ЕКСПЛУАТАЦІЮ ПІДТВЕРДЖЕНО", "КРИТИЧНИЙ", "CVE-2026-55556"]


def test_voice_phishing_keeps_sso_and_the_group_name() -> None:
    ua = labels(build("vishing").for_locale("ua"))
    assert ua == ["ГОЛОСОВИЙ ФІШИНГ", "Inception", "SSO", "СИСТЕМА ЄДИНОГО ВХОДУ"]
    assert "ТЕЛЕФОННИЙ ФІШИНГ" not in ua and "ЄДИНИЙ ВХІД" not in ua
    assert ua.count("SSO") == 1                                         # the compact card keeps the acronym


@pytest.mark.parametrize("name", IDS)
def test_translated_text_never_overlaps_other_text(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Longer Ukrainian labels keep to their space: no two text runs of the UA image
    overlap unless the same two runs overlap in the English image too."""
    def runs_of(b: B.EditorialBrief) -> list[tuple[float, float, float, float]]:
        out: list[tuple[float, float, float, float]] = []
        real = T.text_path

        def spy(s: str, x: float, y: float, size: float, **kw: Any) -> tuple[str, float]:
            svg, w = real(s, x, y, size, **kw)
            if svg:
                a = kw.get("anchor", "start")
                x0 = x - w if a == "end" else x - w / 2 if a == "middle" else x
                out.append((x0, x0 + w, y - size * 0.72, y + size * 0.2))
            return svg, w
        monkeypatch.setattr(T, "text_path", spy)
        render_doc(b)
        monkeypatch.setattr(T, "text_path", real)
        return out

    def overlaps(rs: list[tuple[float, float, float, float]]) -> set[tuple[int, int]]:
        return {(i, j) for i, a in enumerate(rs) for j, c in enumerate(rs) if i < j
                and a[0] < c[1] - 2 and c[0] < a[1] - 2 and a[2] < c[3] - 2 and c[2] < a[3] - 2}
    b = build(name)
    en, ua = runs_of(b), runs_of(b.for_locale("ua"))
    if name in TEXT_FREE:
        assert en == ua == []                                           # no text in either edition
        return
    assert en and len(ua) == len(en)                                    # same composition, same text runs
    assert overlaps(ua) <= overlaps(en)


# ---------------------------------------------------------------- final pass (26 Nov 2026): terms, context, numbers

def test_the_approved_refinements() -> None:
    assert L.tr("SECURITY ADVISORY", "ua") == "ПОПЕРЕДЖЕННЯ ПРО БЕЗПЕКУ"
    assert L.tr("COMPROMISE CONFIRMED", "ua") == "КОМПРОМЕТАЦІЮ ПІДТВЕРДЖЕНО"
    assert L.tr("UNDER INVESTIGATION", "ua") == "ТРИВАЄ РОЗСЛІДУВАННЯ"
    assert L.tr("PATCHING URGED", "ua") == "РЕКОМЕНДУЮТЬ ВСТАНОВИТИ ОНОВЛЕННЯ"
    assert L.count("credit unions", "40", "ua") == "кредитних спілок"
    # the earlier approvals stay
    assert (L.tr("ADVISORY", "ua"), L.tr("VOICE PHISHING", "ua"), L.tr("SINGLE SIGN-ON", "ua"), L.tr("SSO", "ua")) == (
        "ПОПЕРЕДЖЕННЯ", "ГОЛОСОВИЙ ФІШИНГ", "СИСТЕМА ЄДИНОГО ВХОДУ", "SSO")


def test_retired_wording_is_gone() -> None:
    values = " | ".join(L.UA.values())
    for old in ("БЮЛЕТЕНЬ", "НІБИТО", "ТЕРМІНОВО ОНОВІТЬ", "Є ДОКАЗ КОНЦЕПЦІЇ", "підробний", "НЕ ПІДТВЕРДЖЕНО",
                "ЗЛАМ ПІДТВЕРДЖЕНО", "ЄДИНИЙ ВХІД", "ТЕЛЕФОННИЙ ФІШИНГ"):
        assert old not in values, old
    assert L.UA["ZERO-DAY"] == "ВРАЗЛИВІСТЬ НУЛЬОВОГО ДНЯ"          # never the bare genitive "НУЛЬОВОГО ДНЯ"
    assert "ГОЛОСОВИЙ ФІШИНГ" not in L.UA.get("SSO", "SSO")


@pytest.mark.parametrize("value,form", [
    ("1", 0), ("21", 0), ("101", 0), ("2", 1), ("3", 1), ("4", 1), ("22", 1), ("34", 1), ("0", 2), ("5", 2),
    ("11", 2), ("12", 2), ("14", 2), ("20", 2), ("25", 2), ("111", 2), ("112", 2), ("40,000", 2), ("4,000+", 2),
    ("~150,000", 2), ("1,001", 0), ("2,5", 3), ("37.6", 3), ("37,6 млн", 2), ("6.4M", 2), ("2 млрд", 2),
    ("178+", 2), ("~23", 1), ("$40,5 млн", 2),
])
def test_ukrainian_plural_rules(value: str, form: int) -> None:
    assert L.plural(value) == form


def test_count_nouns_agree_with_their_number() -> None:
    assert [L.count("flaws", n, "ua") for n in ("1", "3", "5", "21", "23", "11")] == [
        "вразливість", "вразливості", "вразливостей", "вразливість", "вразливості", "вразливостей"]
    assert [L.count("years", n, "ua") for n in ("1", "2", "6")] == ["рік", "роки", "років"]
    assert [L.count("years after up to", n, "ua") for n in ("1", "2", "21", "27")] == ["року", "років", "року", "років"]
    assert L.count("people", "2", "ua") == "людини" and L.count("records", "2 млн", "ua") == "записів"
    assert L.count("flaws", "3", "en") == "flaws"                      # English never changes


def test_notified_and_affected_keep_who_they_are() -> None:
    for who, word in (("customers", "клієнт"), ("employees", "працівник"), ("drivers", "вод"),
                      ("subscribers", "підписник")):
        for n in ("1", "3", "40,000"):
            assert word in L.count(f"{who} notified", n, "ua") and word in L.count(f"{who} affected", n, "ua")
    assert L.count("customers notified", "1", "ua") == "повідомлений клієнт"
    assert L.count("customers notified", "3", "ua") == "повідомлені клієнти"
    assert L.count("drivers notified", "~150,000", "ua") == "повідомлених водіїв"
    assert L.count("employees affected", "22", "ua") == "постраждалі працівники"


@pytest.mark.parametrize("version,word", [("1.31.9", "ВИПРАВЛЕНО В"), ("15.2", "ВИПРАВЛЕНО В"),
                                          ("v2.4.71", "ВИПРАВЛЕНО У"), ("8.1", "ВИПРАВЛЕНО У"),
                                          ("2026.1", "ВИПРАВЛЕНО В")])
def test_fixed_in_follows_the_word_after_it(version: str, word: str) -> None:
    assert L.fixed_in(version, "ua") == word and L.fixed_in(version, "en") == "FIXED IN"


def _adv(title: str, body: str) -> B.EditorialBrief:
    b = B.build(story(title, body, key="s:poc", category="vulnerability"))
    assert b.scene == "vuln_advisory"
    return b


def test_a_proof_of_concept_reads_by_what_the_sources_say() -> None:
    demo = _adv("Researchers demonstrate sandbox escape flaw in Acme Browser",
                "Researchers demonstrated a sandbox escape in Acme Browser (CVE-2026-40001) at a conference.")
    code = _adv("Ruby warns 5 flaws have proof-of-concept exploits",
                "For five of them, proof-of-concept exploits have shown that crafted input can run code "
                "(CVE-2026-40002).")
    for b, ua_word in ((demo, "ДЕМОНСТРАЦІЯ КОНЦЕПЦІЇ"), (code, "Є PoC-ЕКСПЛОЙТ")):
        assert "PROOF OF CONCEPT" in labels(b)                         # the English badge is one word for both
        ua = labels(b.for_locale("ua"))
        assert ua_word in ua and not any("ДОКАЗ" in x for x in ua)
        assert ua_word in B.alt_text(b.for_locale("ua"))["ua"]


def test_a_claimed_breach_is_stamped_as_a_claim() -> None:
    for title, body, word in (
            ("Acme Bank investigating alleged data breach claimed by hackers",
             "Hackers claimed a data breach at Acme Bank, saying they stole customer data. Acme Bank is investigating "
             "the alleged breach.", "ЗАЯВА ПРО ЗЛАМ"),
            ("Acme Bank investigating alleged data breach and leak claimed by hackers",
             "Hackers claimed a data breach at Acme Bank and say they leaked customer data. Acme Bank is investigating "
             "the alleged breach.", "ЗАЯВА ПРО ВИТІК")):
        b = B.build(story(title, body, key="s:claim", category="breach"))
        assert b.scene == "breach_notice"
        en, ua = labels(b), labels(b.for_locale("ua"))
        assert "ALLEGED" in en and word in ua
        assert not any(x in ("НІБИТО", "НЕ ПІДТВЕРДЖЕНО") for x in ua)
        assert f"«{word}»" in B.alt_text(b.for_locale("ua"))["ua"]


def test_the_nine_remaining_scenes_are_localized() -> None:
    assert {"mfa_policy", "police_takedown", "ai_offensive_tool", "cloud_breach", "court_case", "credential_exposure",
            "end_of_support", "weekly_recap", "hpc_hall", "dev_supply_chain"} <= L.LOCALIZED_SCENES


@pytest.mark.parametrize("name,ua", [
    ("police_case", ["УГРУПОВАННЯ ВИМАГАЧІВ", "ЗАТРИМАНО", "Влада України + ФБР", "ПОНАД 40,5\u00a0млн\u00a0дол.",
                     "викупу"]),
    ("police_seize", ["ВИЛУЧЕНО", "LummaStealer", "6,4 млн", "викрадених логінів"]),
    ("court_years", ["СТРОК УВ'ЯЗНЕННЯ", "6 років", "ЗАСУДЖЕНО"]),
    ("court_upto", ["ЗАГРОЖУЄ ДО", "21 року", "ЕКСТРАДОВАНО"]),
    ("court_gavel", ["У СУДІ", "ОБВИНУВАЧЕНО"]),
    ("eos", ["ПІДТРИМКУ ПРИПИНЕНО", "SonicWall", "Брандмауери Gen 6", "без оновлень безпеки", "списати й замінити"]),
    ("creds", ["МАЙЖЕ 2 МЛРД", "ЛОГІНІВ І ПАРОЛІВ", "СЕРЕД НИХ", "БЛИЗЬКО 400 ТИС.", "ДОКУМЕНТІВ", "ВІДКРИТИЙ ДОСТУП",
               "БЕЗ ПАРОЛЯ", "БЕЗ ШИФРУВАННЯ"]),
    ("ai_tool", ["ПЕНТЕСТ", "ARTEX", "ПОПЕРЕДЖЕННЯ ФБР", "ШІ-інструмент для пентестів", "використовують для зламу",
                 "корпоративних мереж"]),
    ("recap", ["Chrome", "0-DAY", "Сайти", "ЗЛАМАНО", "Пароль", "ЗА ЗАМОВЧУВАННЯМ", "Роботи", "ЗА ЗАМОВЧУВАННЯМ"]),
    ("hpc", ["ВИМКНЕНО", "після зламу"]),
    ("mfa", ["Microsoft", "пароль + MFA"]),
    ("dev_ext", ["МАРКЕТПЛЕЙС OPENVSX", "Claude Code", "розширення", "ТРОЯНІЗОВАНО", "вміст у повідомленнях не описано",
                 "ВИДАНО", "Anthropic"]),
    ("mfa_default", ["admin:admin", "Zyxel", "без другого фактора"]),
])
def test_a_newly_localized_scene_reads_ukrainian(name: str, ua: list[str]) -> None:
    got = labels(build(name).for_locale("ua"))
    assert [x for i, x in enumerate(got) if i == 0 or x != got[i - 1]] == ua      # the tape repeats its word


def test_a_scene_without_renderer_words_draws_one_file_for_both_editions() -> None:
    b = build("cloud")
    assert render_v4(b) == render_v4(b.for_locale("ua"))               # content-addressed: one shared file


@pytest.mark.parametrize("name", ["sites_one", "ai_audit", "telecom_ops"])
def test_scenes_without_renderer_words_are_localized_as_one_shared_file(name: str) -> None:
    """O95: compromised_sites, ai_code_audit and telecom draw no renderer words,
    so the UA edition shows the same file with its Ukrainian alt text. Before
    they were listed, the UA edition had no image at all."""
    b = build(name)
    assert b.scene in L.LOCALIZED_SCENES
    assert render_v4(b) == render_v4(b.for_locale("ua"))
    ua_alt = B.alt_text(b.for_locale("ua"))["ua"]
    assert re.search(r"[А-Яа-яІіЇїЄєҐґ]", ua_alt) and ua_alt != B.alt_text(b)["en"]


# ---------------------------------------------------------------- final corrections (26 Nov 2026)

def test_agencies_os_and_firewalls_read_ukrainian_only_in_ukrainian() -> None:
    assert [L.tr(x, "ua") for x in ("FBI", "Europol", "Interpol", "OS", "firewalls")] == [
        "ФБР", "Європол", "Інтерпол", "ОС", "брандмауери"]
    assert [L.tr(x, "en") for x in ("FBI", "Europol", "Interpol", "OS")] == ["FBI", "Europol", "Interpol", "OS"]
    assert L.tr("SSO", "ua") == "SSO"
    assert "FBI WARNING" in labels(build("ai_tool")) and "ПОПЕРЕДЖЕННЯ ФБР" in labels(build("ai_tool").for_locale("ua"))
    assert "Нацполіція + ФБР" in labels(build("police_call").for_locale("ua"))
    assert "National Police + FBI" in labels(build("police_call"))
    eos = labels(build("eos").for_locale("ua"))
    assert "Брандмауери Gen 6" in eos and "Gen 6 firewalls" in labels(build("eos"))


def test_the_irish_qualifier_is_restored() -> None:
    b = build("breach_supplier")
    assert labels(b)[:2] == ["40", "Irish credit unions"]
    ua = labels(b.for_locale("ua"))
    assert ua[:2] == ["40", "ірландських кредитних спілок"]
    assert "«40 ірландських кредитних спілок»" in B.alt_text(b.for_locale("ua"))["ua"]


@pytest.mark.parametrize("value,want", [("1", "ірландська кредитна спілка"), ("3", "ірландські кредитні спілки"),
                                        ("40", "ірландських кредитних спілок"),
                                        ("21", "ірландська кредитна спілка")])
def test_a_qualifier_agrees_with_the_noun_and_the_number(value: str, want: str) -> None:
    assert L.qualified("Irish", "credit unions", value, "ua") == want
    assert L.qualified("Irish", "credit unions", value, "en") == "Irish credit unions"
    assert L.qualified("regional", "banks", "2", "ua") == "регіональні банки"
    assert L.qualified("US", "hospitals", "12", "ua") == "американських лікарень"
    assert L.qualified("local", "councils", "1", "ua") == "місцева рада"


def test_an_unknown_qualifier_is_never_dropped() -> None:
    with pytest.raises(L.MissingLabel):
        L.qualified("Zubrowkan", "credit unions", "40", "ua")


@pytest.mark.parametrize("text,key", [
    ("police arrested five suspects in kyiv", "ARRESTED"),
    ("the fbi arrested the gang members", "ARRESTED"),
    ("the court remanded the suspect in custody", "ARRESTED FORMAL"),
    ("суд заарештував підозрюваного", "ARRESTED FORMAL"),
    ("суд обрав запобіжний захід у вигляді тримання під вартою", "ARRESTED FORMAL"),
])
def test_an_arrest_is_custody_unless_the_sources_say_formal_arrest(text: str, key: str) -> None:
    assert L.arrest_key(text) == key
    assert L.tr(key, "ua") == ("ЗААРЕШТОВАНО" if key == "ARRESTED FORMAL" else "ЗАТРИМАНО")


def test_the_police_tape_says_custody_for_a_police_arrest() -> None:
    ua = labels(build("police_case").for_locale("ua"))
    assert "ЗАТРИМАНО" in ua and "ЗААРЕШТОВАНО" not in ua
    b = B.build(story("Police arrest ransomware gang members; court remands them in custody",
                      "Police arrested five members of a ransomware gang. The court remanded them in custody.",
                      key="s:remand", category="ransomware"))
    assert b.scene == "police_takedown"
    ua = labels(b.for_locale("ua"))
    assert "ЗААРЕШТОВАНО" in ua and "ЗАТРИМАНО" not in ua and "ARRESTED" in labels(b)
    assert "«заарештовано»" in B.alt_text(b.for_locale("ua"))["ua"]


@pytest.mark.parametrize("value,want", [
    ("40,000", "40\u00a0000"), ("~150,000", "~150\u00a0000"), ("4,000+", "4\u00a0000+"),
    ("1,234,567", "1\u00a0234\u00a0567"),
    ("265,000", "265\u00a0000"), ("37.6M", "37,6 млн"), ("$40.5M", "40,5\u00a0млн\u00a0дол."), ("2.5", "2,5"),
    ("178+", "178+"),
    ("40", "40"), ("CVE-2026-55556", "CVE-2026-55556"), ("v2.4.71", "v2.4.71"), ("1.31.9", "1.31.9"),
])
def test_ukrainian_figures_group_digits_and_keep_the_value(value: str, want: str) -> None:
    assert L.figure(value, "ua") == want
    assert L.figure(value, "en") == value
    assert re.sub(r"\D", "", L.figure(value, "ua")) == re.sub(r"\D", "", value)      # same digits, same value


def test_a_non_breaking_space_is_drawn_as_a_space() -> None:
    for font in ("ui", "ui_bold", "display", "mono", "mono_bold"):
        assert T.supported("40\u00a0000", font) == "40\u00a0000"
        assert T.measure("40\u00a0000", 40, font) == T.measure("40 000", 40, font)


# ---------------------------------------------------------------- micro-fix: US DOJ, TROJANIZED, dollars

def test_us_doj_full_where_it_fits_compact_otherwise() -> None:
    assert L.tr("US DOJ", "ua") == "Мін'юст США" and L.tr("US DOJ FULL", "ua") == "Міністерство юстиції США"
    assert L.tr("US DOJ", "en") == "US DOJ"
    alone = B.build(story("Justice Department charges hacker over $40.5M crypto heist",
                          "The Justice Department charged a hacker; the US DOJ said he stole over $40.5 million.",
                          key="s:doj1", category="other"))
    crowd = B.build(story("US DOJ charges ransomware gang members after FBI investigation",
                          "The US DOJ charged members of a ransomware gang; the Justice Department said they "
                          "collected over $40.5 million in ransoms.", key="s:doj2", category="other"))
    assert alone.scene == crowd.scene == "police_takedown"
    assert "Міністерство юстиції США" in labels(alone.for_locale("ua")) and "US DOJ" in labels(alone)
    ua = labels(crowd.for_locale("ua"))
    assert any(x.endswith("+ Мін'юст США") for x in ua) and not any("US DOJ" in x for x in ua)
    assert "Міністерство юстиції США" in B.alt_text(crowd.for_locale("ua"))["ua"]     # the alt has room


def test_trojanized_is_a_trojan_status_never_generic_infection() -> None:
    assert L.tr("TROJANIZED", "ua") == "ТРОЯНІЗОВАНО" and L.tr("TROJANIZED ADJ", "ua") == "ТРОЯНІЗОВАНИЙ"
    assert "ЗАРАЖЕНО" not in L.UA.values()
    ext = labels(build("dev_ext").for_locale("ua"))
    assert "ТРОЯНІЗОВАНО" in ext and "TROJANIZED" in labels(build("dev_ext"))
    b = B.build(story("ThreatsDay: booby-trapped Notepad++ update, Chrome flaw, robot takeover + 8 More Stories",
                      "This week: a booby-trapped Notepad++ update delivered malware; a Chrome flaw; robots open to "
                      "takeover.", key="s:wk", category="other"))
    assert b.scene == "weekly_recap"
    assert "TROJANIZED" in labels(b) and "ТРОЯНІЗОВАНО" in labels(b.for_locale("ua"))


@pytest.mark.parametrize("value,want", [
    ("$40.5M", "40,5\u00a0млн\u00a0дол."), ("$2.5M", "2,5\u00a0млн\u00a0дол."), ("$25M", "25\u00a0млн\u00a0дол."),
    ("$1.2B", "1,2\u00a0млрд\u00a0дол."), ("$500", "500\u00a0дол."), ("$1,200", "1\u00a0200\u00a0дол."),
    ("~$40.5M+", "~40,5\u00a0млн+\u00a0дол."),
])
def test_dollars_follow_the_amount_in_ukrainian(value: str, want: str) -> None:
    assert L.figure(value, "ua") == want and L.figure(value, "en") == value
    assert re.sub(r"\D", "", L.figure(value, "ua")) == re.sub(r"\D", "", value)     # the value is the source's


def test_money_tags_and_covers_read_dollars_after_the_amount() -> None:
    assert "ПОНАД 40,5\u00a0млн\u00a0дол." in labels(build("police_case").for_locale("ua"))
    assert not any("$" in x for x in labels(build("police_case").for_locale("ua")))
    assert "OVER $40.5M" in labels(build("police_case"))


# ---------------------------------------------------------------- the dictionary

def test_a_missing_label_fails_loudly() -> None:
    with pytest.raises(L.MissingLabel):
        L.tr("SOMETHING NEW", "ua")
    assert L.tr("SOMETHING NEW", "en") == "SOMETHING NEW"
    assert L.tr("+3 more", "ua") == "і ще 3" and L.tr("SSO", "ua") == "SSO"


def test_a_notice_of_suspicion_is_never_drawn_as_charged() -> None:
    """A Ukrainian повідомлення про підозру is not an indictment: the UA tape reads ПІДОЗРА
    (the English image keeps its word)."""
    b = B.build(story("Кіберполіція та СБУ повідомили про підозру учасникам хакерського угруповання",
                      "Кіберполіція та СБУ повідомили про підозру трьом учасникам хакерського угруповання.",
                      key="s:suspicion", category="other"))
    assert b.scene == "police_takedown" and "CHARGED" in labels(b)
    ua = labels(b.for_locale("ua"))
    assert "ПІДОЗРА" in ua and "ОБВИНУВАЧЕНО" not in ua
    assert "«підозра»" in B.alt_text(b.for_locale("ua"))["ua"]
    assert "ОБВИНУВАЧЕНО" in labels(build("court_gavel").for_locale("ua"))     # a real indictment stays


def test_a_counted_noun_without_a_figure_is_nominative() -> None:
    assert L.bare("accounts", "ua") == "акаунти" and L.bare("accounts", "en") == "accounts"
    assert L.count("accounts", "5", "ua") == "акаунтів"                        # after a number: genitive


def test_court_alt_strokes_agree_with_the_number() -> None:
    from cyberalertx.media.v4.scenes.court_case import _LEAKED_VIDEOS, _STROKES, _ua_count
    assert [_ua_count(n, _STROKES) for n in ("1", "3", "6", "21")] == ["1 риска", "3 риски", "6 рисок", "21 риска"]
    assert _ua_count("", _LEAKED_VIDEOS) == "злиті відео" and _ua_count("2", _LEAKED_VIDEOS) == "2 злиті відео"


def test_reviewed_wording_dec_2026() -> None:
    assert L.tr("EXPLOITED FLAG", "ua") == "ВЖЕ АТАКУЮТЬ" and L.tr("GUILTY PLEA", "ua") == "ВИЗНАННЯ ВИНИ"
    assert L.tr("PRISON SENTENCE", "ua") == "СТРОК УВ'ЯЗНЕННЯ" and L.tr("after a security breach", "ua") == "після зламу"
    assert L.count("retailers", "5", "ua") == "ритейлерів"


def test_figures_keep_their_number_and_change_only_the_unit() -> None:
    assert L.figure("~37.6M+", "ua") == "~37,6 млн+" and L.figure("$2.5M", "ua") == "2,5\u00a0млн\u00a0дол."
    assert L.figure("40,000", "ua") == "40\u00a0000" and L.figure("$2.5M", "en") == "$2.5M"
    assert L.figure("40,000", "en") == "40,000"


def test_every_ukrainian_label_can_be_drawn_in_every_font() -> None:
    for ua in L.UA.values():
        for font in ("display", "ui", "ui_bold", "mono", "mono_bold"):
            assert T.supported(ua, font) == ua, (ua, font)


def test_the_glyph_table_kept_every_glyph_it_had() -> None:
    """Cyrillic was added; no Latin glyph changed (English images stay byte-identical)."""
    raw = json.loads((Path(T.__file__).with_name("glyphs.json")).read_text(encoding="utf-8"))["fonts"]
    old = {k: {c: v for c, v in sorted(f["glyphs"].items()) if not "Ѐ" <= c <= "ӿ"
               and c not in "’ʼ«»„“”"} for k, f in sorted(raw.items())}
    digest = hashlib.sha256(json.dumps(old, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert digest == "763778adbd50a66e8a6e7630ab6140e2d6c0342d703303ec92e78d7b664949bc"


# ---------------------------------------------------------------- assets: identity, sharing, fallback

def _asset(store: MediaStore, key: str, locale: str, model: str, fp: str = "f" * 16, data: bytes | None = None) -> str:
    from cyberalertx.media.v4.render import render
    b = build("adv_exploited")
    data = data or render(b if locale != "ua" else b.for_locale("ua")).encode()
    sha, mime, w, h = store.save_bytes(data, declared_mime="image/svg+xml")
    aid = f"illus:{key}" + (":ua" if locale == "ua" else "")
    store.put(MediaAsset(asset_id=aid, story_key=key, asset_type="editorial_illustration", locale=locale,
                         storage_key=f"{sha}.svg", status="validated", generation_model=model, members=[fp],
                         alt_text={"en": "en alt", "ua": "ua alt"}, width=w, height=h))
    return sha[:16]


@pytest.fixture
def localized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CYBERALERTX_MEDIA_LOCALIZED_IMAGES", "1")


def test_each_edition_resolves_its_own_image(tmp_path: Path, localized: None) -> None:
    store = MediaStore(tmp_path)
    en = _asset(store, "s:a", "en", V4)
    ua = _asset(store, "s:a", "ua", V4)
    assert en != ua
    assert engine.illustration_payload(store, "f" * 16, "en")["asset_id"] == en          # type: ignore[index]
    assert engine.illustration_payload(store, "f" * 16, "ua")["asset_id"] == ua          # type: ignore[index]


def test_a_legacy_english_v4_image_is_withheld_from_the_ukrainian_edition(tmp_path: Path, localized: None) -> None:
    store = MediaStore(tmp_path)
    _asset(store, "s:a", "", V4)                                      # drawn before per-edition images
    assert engine.illustration_payload(store, "f" * 16, "en") is not None
    assert engine.illustration_payload(store, "f" * 16, "ua") is None   # no English words on a Ukrainian page


def test_text_free_artwork_is_shared(tmp_path: Path, localized: None) -> None:
    store = MediaStore(tmp_path)
    aid = _asset(store, "s:a", "", "cax-svg-3")
    assert engine.illustration_payload(store, "f" * 16, "ua")["asset_id"] == aid          # type: ignore[index]


def test_with_localization_off_every_edition_shows_the_shared_image(tmp_path: Path,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CYBERALERTX_MEDIA_LOCALIZED_IMAGES", raising=False)
    store = MediaStore(tmp_path)
    en = _asset(store, "s:a", "en", V4)
    _asset(store, "s:a", "ua", V4)
    assert engine.illustration_payload(store, "f" * 16, "ua")["asset_id"] == en          # type: ignore[index]


def test_a_superseded_twin_is_never_served_but_its_url_still_works(tmp_path: Path, localized: None) -> None:
    store = MediaStore(tmp_path)
    _asset(store, "s:a", "en", V4)
    ua = _asset(store, "s:a", "ua", V4)
    twin = store.get("illus:s:a:ua")
    assert twin is not None
    twin.status = "superseded"
    store.put(twin)
    assert engine.illustration_payload(store, "f" * 16, "ua") is None   # not chosen for a page any more
    got = store.open_file(ua)                                         # but its URL keeps working
    assert got is not None and got[1] == "image/svg+xml"


def _story(name: str) -> Any:
    _, title, body, cat, _ = next(f for f in FIXTURES if f[0] == name)
    s = story(title, body, key=f"s:{name}", category=cat)
    return s


def test_localize_variant_creates_the_twin_and_shares_text_free_files(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    for name in ("adv_exploited", "phish"):
        st = _story(name)
        plan = plan_for(st, V4)
        en = MediaAsset(asset_id=f"illus:{st.key}", story_key=st.key, asset_type="editorial_illustration",
                        locale="en", status="validated", generation_model=V4, content_hash=plan.inputs_hash,
                        members=[m.fingerprint for m in st.members])
        sha, *_ = store.save_bytes(render_plan(plan), declared_mime="image/svg+xml")
        en.storage_key = f"{sha}.svg"
        store.put(en)
        assert engine.localize_variant(store, st, plan, en, dry_run=True) == "dry run"
        assert store.get(f"illus:{st.key}:ua") is None                   # dry run: nothing written
        assert engine.localize_variant(store, st, plan, en) == "created"
        ua = store.get(f"illus:{st.key}:ua")
        assert ua is not None and ua.locale == "ua" and ua.content_hash == B.inputs_hash(plan.brief.for_locale("ua"))
        assert (ua.storage_key == en.storage_key) is (name == "phish")   # text-free: one file for both
        assert engine.localize_variant(store, st, plan, en) == "current"  # idempotent
    assert len(list(store.files.glob("*.svg"))) == 3                      # 2 EN files + 1 UA (phish shares)


def test_a_scene_without_ukrainian_words_gets_the_ukrainian_cover(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    st = story("Police arrest ransomware gang members in Kyiv", "Police arrested five suspects.", key="s:pol",
               category="ransomware")
    plan = plan_for(st, V4)
    # every live scene is localized now; the path stays covered for a scene added later
    monkeypatch.setattr(L, "LOCALIZED_SCENES", L.LOCALIZED_SCENES - {plan.brief.scene})
    assert not L.is_localized(plan.brief.scene)
    en = MediaAsset(asset_id="illus:s:pol", story_key="s:pol", asset_type="editorial_illustration",
                    status="validated", generation_model=V4)
    store = MediaStore(tmp_path)
    assert engine.localize_variant(store, st, plan, en) == "created"          # O113: never no picture at all
    twin = store.get("illus:s:pol:ua")
    assert twin is not None and twin.content_hash == B.inputs_hash(plan.brief.as_cover().for_locale("ua"))
    assert "редакційна обкладинка" in twin.alt_text["ua"]


# ---------------------------------------------------------------- every surface takes its edition's image

def _payload(en: str = "aaaaaaaaaaaaaaaa", ua: str | None = "bbbbbbbbbbbbbbbb") -> dict[str, Any]:
    def blk(a: str, loc: str) -> dict[str, Any]:
        return {"asset_id": a, "alt": {loc: f"{loc} alt"}, "width": 1600, "height": 900}
    return {"id": "f" * 16, "media": {"illustration": blk(en, "en"),
                                      "illustrations": {"en": blk(en, "en"), "ua": blk(ua, "ua") if ua else None}}}


def test_edition_illustration_reads_the_edition_and_old_payloads() -> None:
    p = _payload()
    assert edition_illustration(p, "en")["asset_id"] == "aaaaaaaaaaaaaaaa"
    assert edition_illustration(p, "ua")["asset_id"] == "bbbbbbbbbbbbbbbb"
    assert edition_illustration(_payload(ua=None), "ua") == {}                 # none rather than English words
    old = {"media": {"illustration": {"asset_id": "cccccccccccccccc"}}}
    assert edition_illustration(old, "ua")["asset_id"] == "cccccccccccccccc"   # an older payload: one shared image


def test_telegram_sends_each_channel_its_editions_image() -> None:
    from types import SimpleNamespace
    from tests.test_publication import settings
    from cyberalertx.publish.destinations import TelegramDestination
    d = TelegramDestination(settings(require_illustration=True), ledger_path=Path("/nonexistent/ledger.jsonl"))
    base = {"id": "f" * 16, "source": "Src", "source_url": "https://e.test/x", "threat_level": "High",
            "category": "vulnerability", "actionability_level": "urgent_action", "published_at": "2026-11-26T00:00:00+00:00",
            "translations": {"en": {"title": "Drupal flaw exploited", "plain_summary": "Attackers exploit Drupal.",
                                    "short_summary": "Attackers exploit Drupal sites."},
                             "ua": {"title": "Вразливість Drupal експлуатують", "plain_summary": "Зловмисники атакують Drupal.",
                                    "short_summary": "Зловмисники атакують сайти на Drupal."}}}
    for loc, want in (("en", "aaaaaaaaaaaaaaaa"), ("ua", "bbbbbbbbbbbbbbbb")):
        job = SimpleNamespace(locale=loc, publication_type="initial", article_published_at="", job_id=f"j:{loc}",
                              story_key="s:x")
        prep = d.prepare(job, {**base, **_payload()})
        assert f"/media/{want}/telegram.png" in prep.media_url
    from cyberalertx.publish.destinations import DeliveryError
    with pytest.raises(DeliveryError, match="waiting for the story's illustration"):
        d.prepare(SimpleNamespace(locale="ua", publication_type="initial", article_published_at="", job_id="j",
                                  story_key="s:x"), {**base, **_payload(ua=None)})


def test_threads_posts_each_account_its_editions_image() -> None:
    from cyberalertx.tools.threads import story_post
    p = {**_payload(), "source": "Src", "source_url": "https://e.test/x", "threat_level": "High",
         "translations": {"en": {"title": "Drupal flaw exploited", "short_summary": "Attackers exploit Drupal.",
                                 "plain_summary": "Attackers exploit Drupal sites."},
                          "ua": {"title": "Вразливість Drupal", "short_summary": "Зловмисники атакують Drupal.",
                                 "plain_summary": "Зловмисники атакують сайти Drupal."}}}
    for loc, want in (("en", "aaaaaaaaaaaaaaaa"), ("ua", "bbbbbbbbbbbbbbbb")):
        try:
            out = story_post(p, loc, "https://cyberalertx.com")
        except ValueError:
            continue                                                  # a format gate, not the image choice
        assert f"/media/{want}/" in out["image"] and out["alt"] == f"{loc} alt"


def test_cards_and_edition_hash_use_the_editions_art() -> None:
    from cyberalertx.media.cards import card_inputs
    from cyberalertx.publish.destinations import edition_hash
    p = {**_payload(), "translations": {"en": {"title": "T"}, "ua": {"title": "Т"}}}
    assert card_inputs(p, "en")["art"] == "aaaaaaaaaaaaaaaa"            # type: ignore[index]
    assert card_inputs(p, "ua")["art"] == "bbbbbbbbbbbbbbbb"            # type: ignore[index]
    q = {**p, "media": {**p["media"], "illustrations": {**p["media"]["illustrations"], "ua": {"asset_id": "c" * 16}}}}
    assert edition_hash(p, "en") == edition_hash(q, "en") and edition_hash(p, "ua") != edition_hash(q, "ua")


def test_the_api_payload_carries_both_editions(tmp_path: Path, localized: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from cyberalertx.api import app as A
    from tests.test_api import _FakeService, _item
    it = _item(url_id="loc")
    store = MediaStore(tmp_path)
    en = _asset(store, "s:a", "en", V4, fp=it.fingerprint)
    ua = _asset(store, "s:a", "ua", V4, fp=it.fingerprint)
    monkeypatch.setattr(A, "_media_store", lambda: store)
    media = _FakeService([it]).render(it)["media"]
    assert media["illustration"]["asset_id"] == en
    assert media["illustrations"]["en"]["asset_id"] == en and media["illustrations"]["ua"]["asset_id"] == ua
