"""Threads image gate vs the V4.1 renderer's own labels (25 Nov 2026).

Four High stories were refused for Threads because their cover alt text quoted
the renderer's heading or status tag ('COMPROMISE CONFIRMED', 'EXPLOITATION',
'CONFIRMED', 'REPORT') and the gate read those words as names the source does
not give. They are labels chosen from fixed tables (media/v4/alt_labels.py),
each supported by its source. The gate now removes exactly those quoted labels
before it looks for names; names, numbers and any other quoted text are still
checked.
"""
from __future__ import annotations

import pathlib
import re
from typing import Any

import pytest

from cyberalertx.media.v4 import alt_labels as L
from cyberalertx.media.v4.scenes import dossier, police_takedown, vuln_advisory
from cyberalertx.threads import editorial as E

REPO = pathlib.Path(__file__).resolve().parents[1]


def ev(headline: str, text: str, alt_en: str, *, titles: tuple[str, str] = ("", ""), outlet: str = "The Hacker News",
       alt_ua: str = "") -> E.Evidence:
    return E.Evidence(article_id="x", outlet=outlet, headline=headline, text=text, url="https://e.test/x",
                      published_at="2026-11-24T15:49:05+00:00", edition_titles=titles,
                      image_alt={"en": alt_en, **({"ua": alt_ua} if alt_ua else {})})


# ---------------------------------------------------------------- the four production rejections (25 Nov)

CASES: dict[str, E.Evidence] = {
    "radware a251bdbac4c3ddf9": ev(
        "Radware discloses breach exposing customer cloud access keys",
        "Cybersecurity company Radware says attackers gained access to some of its customers' account details and "
        "cloud access keys through an unsecured internal Cloud WAF (Web Application Firewall) management API that "
        "was left exposed online.",
        "Illustration: an editorial cover reading 'Radware' under the heading 'BREACH', tagged 'COMPROMISE "
        "CONFIRMED', over an open-padlock emblem.", outlet="BleepingComputer",
        titles=("Attackers reached Radware customers' cloud keys through an exposed internal API", "")),
    "check point 53f2a1acf59665bb": ev(
        "Hackers compromise Check Point Servers in 22 organizations",
        "Threat actors have exploited multiple vulnerabilities to compromise two dozen Check Point Security "
        "management servers in an ongoing campaign targeting 22 organizations.",
        "Illustration: an editorial cover reading 'Check Point' under the heading 'EXPLOITATION', over a "
        "crossed-shield emblem.", outlet="BleepingComputer"),
    "hex.pm c4aa0fb847865c57": ev(
        "Hackers Exploited CVSS 10.0 Hex.pm RCE Flaw to Compromise 6 Package Registry Servers",
        "An attacker ran operating system commands on Monday on six production servers of Hex.pm, the package "
        "registry that Elixir and Erlang developers fetch their dependencies from.",
        "Illustration: an editorial cover reading 'Hex.pm' under the heading 'EXPLOITATION', with 'Elixir' and "
        "'Erlang', tagged 'CONFIRMED', over a crossed-shield emblem."),
    "check point d5f3ce6a4d9a56a9": ev(
        "Hackers Compromise 24 Check Point Management Servers in Suspected AI-Driven Attack Campaign",
        "An unknown threat actor has been using artificial intelligence (AI)-driven offensive tooling in a campaign "
        "targeting Check Point Security Management servers, impacting 22 distinct organizations across the world.",
        "Illustration: an editorial cover reading 'Check Point' under the heading 'REPORT', with 'AI-Driven', "
        "over a document emblem."),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_the_four_refused_covers_now_pass_the_image_gate(case: str) -> None:
    assert E.image_problems(CASES[case]) == []


def test_hex_pm_stays_refused_for_its_draft_not_its_image() -> None:
    """The Hex.pm draft wrote 'OS' for 'operating system': a name the source does not give."""
    d = E.DraftResponse.model_validate({
        "status": "exploited_in_the_wild",
        "en": {"hook": "An attacker ran commands on six Hex.pm servers through one flaw.",
               "what": "The OS commands ran on production servers of Hex.pm, the registry Elixir and Erlang use.",
               "why": "Developers fetch their dependencies from it.", "advice": ""},
        "ua": {"hook": "Зловмисник виконав команди на шести серверах Hex.pm через одну вразливість.",
               "what": "Команди виконано на робочих серверах Hex.pm, реєстру для Elixir і Erlang.",
               "why": "Розробники отримують із нього залежності.", "advice": ""},
        "facts": [{"claim_en": "six servers", "claim_ua": "шість серверів",
                   "quote": "An attacker ran operating system commands on Monday on six production servers of Hex.pm"}],
        "names": [{"en": "Hex.pm", "ua": "Hex.pm"}, {"en": "Elixir", "ua": "Elixir"}, {"en": "Erlang", "ua": "Erlang"}]})
    r = E.check(d, CASES["hex.pm c4aa0fb847865c57"])
    assert r.problems["image"] == []
    assert any("'OS' is not in the source" in p for p in r.problems["accuracy"]) and not r.publishable


# ---------------------------------------------------------------- what the gate still refuses

BASE = CASES["check point 53f2a1acf59665bb"]


def _alt(alt: str) -> E.Evidence:
    return E.Evidence(**{**BASE.__dict__, "image_alt": {"en": alt}})


@pytest.mark.parametrize("alt,flagged", [
    # a product the source does not name, even on a labelled cover
    ("Illustration: an editorial cover reading 'Fortinet' under the heading 'EXPLOITATION', over a crossed-shield "
     "emblem.", "Fortinet"),
    # a label glued to a name is not a bare label
    ("Illustration: an editorial cover reading 'Check Point' under the heading 'EXPLOITATION FortiGate'.", "FortiGate"),
    # a secondary name next to the labels
    ("Illustration: an editorial cover reading 'Check Point' under the heading 'BREACH', with 'Palo Alto', tagged "
     "'CONFIRMED', over an open-padlock emblem.", "Palo"),
    # the same label words outside a quoted label are names again
    ("Illustration: a security advisory for Exploitation Suite, marked 'EXPLOITED'.", "Suite"),
    # a number the source does not give
    ("Illustration: an editorial cover reading 'Check Point' under the heading 'BREACH', and the figure '41' "
     "organizations, over an open-padlock emblem.", "41"),
    # the KEV scene's CISA when the source never mentions it
    ("Illustration: the CISA KEV catalogue marked 'EXPLOITED', listing CVE-2026-129448.", "CISA"),
])
def test_unsupported_names_and_numbers_are_still_refused(alt: str, flagged: str) -> None:
    problems = E.image_problems(_alt(alt))
    assert any(f"'{flagged}" in p for p in problems), problems


def test_labels_are_matched_exactly_not_by_word() -> None:
    assert L.without_labels("a cover tagged 'COMPROMISE CONFIRMED'") == "a cover tagged ''"
    assert L.without_labels("a cover tagged 'COMPROMISE CONFIRMED BY ACME'") == "a cover tagged 'COMPROMISE CONFIRMED BY ACME'"
    assert L.without_labels("reading 'Report'") == "reading 'Report'"          # not a lead the cover ever sets
    assert L.without_labels("reading 'Briefing' under the heading 'REPORT'") == "reading '' under the heading ''"


# ---------------------------------------------------------------- the renderer's vocabulary is covered

def test_every_cover_heading_status_and_fallback_lead_passes_the_gate() -> None:
    from tests.test_editorial_v4 import _brief_for
    source = "Radware says attackers breached and exploited its servers"
    statuses = ["", *dossier._STATUS]
    heads = {"": source, "claim": "Hackers claim Radware breach", "probe": "Radware investigates breach claims",
             "analysis": "Analysis: what the Radware breach means"}
    seen = 0
    for category in dossier._LOOKS:
        for status in statuses:
            for kind, head in heads.items():
                for ents in (("Radware",), ()):
                    b = _brief_for("dossier", category=category, status=status, headline=head, entities=ents,
                                   facts={})
                    alt_en, alt_ua = dossier.alt_for(b)
                    assert E.image_problems(ev(head, source + " " + head, alt_en, alt_ua=alt_ua)) == [], alt_en
                    seen += 1
    assert seen == len(dossier._LOOKS) * len(statuses) * len(heads) * 2


def test_every_table_label_is_known() -> None:
    labels = (set(dossier._STATUS.values()) | set(vuln_advisory._ON_PAPER)
              | {label for _, label in police_takedown._GROUPS} | {w for _, w in police_takedown._ACTIONS}
              | {look.word for look in dossier._LOOKS.values()} | {"SUSPECTS", "END OF SUPPORT"})
    assert labels <= L.ALT_LABELS


def test_every_quoted_capital_label_in_a_scene_alt_text_is_known() -> None:
    """Guard against drift: a new label written inline in a scene's alt text must be added to alt_labels."""
    unknown = {}
    for f in sorted((REPO / "cyberalertx" / "media" / "v4").rglob("*.py")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if "Illustration" in line or "Ілюстрація" in line or re.search(r"\b(en|ua) \+?=", line):
                for m in re.finditer(r"['«]([A-Z][A-Z0-9][A-Z0-9 \-]*[A-Z0-9])['»]", line):
                    if m.group(1) not in L.ALT_LABELS:
                        unknown[m.group(1)] = f"{f.name}:{n}"
    assert unknown == {}


# ---------------------------------------------------------------- a stored draft is re-checked, not rewritten

def test_a_draft_refused_only_for_labels_passes_on_recheck_without_a_new_draft(tmp_path: pathlib.Path) -> None:
    from tests.test_threads_editorial import GOOD, HEAD, TEXT, FakeLLM
    alt = ("Illustration: an editorial cover reading 'Optimizely' under the heading 'EXPLOITATION', tagged "
           "'COMPROMISE CONFIRMED', over a crossed-shield emblem.")
    e = E.Evidence(article_id="a1", outlet="Krebs on Security", headline=HEAD, text=TEXT, url="https://k.test/x",
                   published_at="2026-11-18T12:00:00+00:00",
                   edition_titles=("Optimizely flaw let attackers serve malware on 178 sites", ""),
                   image_alt={"en": alt})
    store = E.DraftStore(tmp_path / "d.json")
    d = E.write(e, FakeLLM(GOOD))
    store.put(d)
    llm: Any = FakeLLM(GOOD)
    resp, review = E.Editorial(store, provider_factory=lambda: llm, items=lambda fp: None).draft(e)
    assert review.publishable and llm.prompts == []


# ---------------------------------------------------------------- Fugaku: the library subject named a place no source gives

def test_the_fugaku_photo_alt_no_longer_names_kobe_and_the_gate_is_unchanged() -> None:
    """The Tier A photo's subject said '(Kobe)'; the story (BleepingComputer, 17 Nov) never does.
    The subject is corrected in the library; the gate still flags the credit line as before."""
    from cyberalertx.media.v4 import brief as v4
    from tests.test_editorial_v4 import _brief_for
    head = "Japan takes Fugaku supercomputer offlline after cyberattack"
    text = ("The Fugaku supercomputer operated by Japan's RIKEN Center for Computational Science has been taken "
            "offline following a security breach.")
    b = _brief_for("hpc_hall", library_id="fugaku-riken-r-ccs", headline=head, text=(head + " " + text).lower())
    alt = v4.alt_text(b)
    assert "Kobe" not in alt["en"] and "Кобе" not in alt["ua"]
    assert alt["en"].startswith("Photograph: Supercomputer Fugaku, RIKEN Center for Computational Science: the machine hall")
    problems = E.image_problems(ev(head, text, alt["en"], alt_ua=alt["ua"], outlet="BleepingComputer"))
    assert not any("Kobe" in p for p in problems)
    assert any("'Barsaka2'" in p for p in problems)               # the credit line is still checked, as before
