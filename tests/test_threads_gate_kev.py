"""Threads editorial gate: three false positives on one legitimate post (26 Nov 2026).

Both Threads posts of breaking story s:08fc7964163383 ("CISA Adds 10 Known
Exploited Vulnerabilities to Catalog") were refused at 06:16 EET. The fixture
is the evidence and the draft exactly as production held them (the rebuilt
evidence digest matches the stored one). Three separate causes:

1. 'CVEs' in EN: the plural of a word in the generic technical vocabulary
   (`_TECH` has "CVE") was read as a name the UA post lacked.
2. 'Catalog' in EN: the writer declared the pair 'KEV Catalog' / 'каталог KEV',
   but the UA text inflects it ("до каталогу KEV") and the pair was matched only
   in its nominative form.
3. '6' in the image alt text: the KEV catalogue image's overflow row
   "'+6 more'" is the source's total (10) minus the 4 IDs drawn, a number the
   source implies but never writes.

The negative tests below keep every real check: an unsupported name, a changed
number, a UA post that drops a name, a pair used in the wrong form, a wrong
overflow count, and any other number in the alt text are still refused.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from cyberalertx.threads import editorial as E

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "threads_kev_2026_11_26.json").read_text(encoding="utf-8"))


def evidence(**over: Any) -> E.Evidence:
    raw = {**FIXTURE["evidence"], **over}
    return E.Evidence(**{**raw, "edition_titles": tuple(raw["edition_titles"])})


def draft(edit: Any = None) -> E.DraftResponse:
    d = copy.deepcopy(FIXTURE["draft"])
    if edit:
        edit(d)
    return E.DraftResponse.model_validate(d)


def problems(d: E.DraftResponse, ev: E.Evidence | None = None) -> list[str]:
    return E.check(d, ev or evidence()).flat()


# ---------------------------------------------------------------- the rejected post, as it was

def test_the_evidence_is_the_one_production_checked() -> None:
    assert evidence().digest() == "b3bd5d0e35621281"


def test_the_rejected_en_and_ua_posts_now_pass_every_gate() -> None:
    review = E.check(draft(), evidence())
    assert review.flat() == [] and review.publishable
    assert review.scores["en_ua_equivalence"] == 5 and review.scores["image_relevance"] == 5


# ---------------------------------------------------------------- 1. "CVEs": vocabulary in the plural

def test_the_plural_of_technical_vocabulary_is_not_a_name() -> None:
    assert E._latin_names("CISA added 10 CVEs to its KEV Catalog.") == {"CISA", "Catalog"}
    assert "PoCs" not in E._latin_names("Two PoCs are public.") and "APIs" not in E._latin_names("Old APIs leak.")


def test_a_plural_that_is_not_vocabulary_is_still_a_name() -> None:
    assert "Mitels" in E._latin_names("Patch the Mitels now.")        # 'Mitel' is a vendor, not vocabulary


# ---------------------------------------------------------------- 2. a declared UA name may be inflected

@pytest.mark.parametrize("ua_text,ok", [
    ("CISA додала 10 CVE до каталогу KEV.", True),        # genitive, as in the post
    ("CISA оновила каталог KEV.", True),                 # nominative, as declared
    ("CISA додала їх у каталозі KEV.", False),           # stem change (г -> з): not matched, stays checked
    ("CISA додала 10 CVE до каталогу CISA.", False),     # the Latin word of the pair must be there
    ("CISA додала 10 CVE до KEV.", False),               # half the pair
    ("CISA додала 10 CVE до каталогізатора KEV.", False),  # another word on the same stem
])
def test_declared_ua_form_matching(ua_text: str, ok: bool) -> None:
    assert E._ua_form_in("каталог KEV", ua_text) is ok


def test_a_ua_post_that_drops_the_name_is_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["ua"]["what"] = ("CISA додала 10 CVE за доказами активної експлуатації: Mitel MiCollab, Danfoss AK-SM 800A, "
                           "HPE Juniper і Vates Xen Orchestra.")
    assert any("'Catalog' is in EN but not in UA" in p for p in problems(draft(edit)))


def test_an_undeclared_ukrainian_rendering_is_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["names"] = [n for n in d["names"] if n["en"] != "KEV Catalog"]
    assert any("'Catalog' is in EN but not in UA" in p for p in problems(draft(edit)))


# ---------------------------------------------------------------- what must still be refused

def test_an_unsupported_name_is_still_refused_in_both_languages() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["en"]["what"] = d["en"]["what"].replace("Vates Xen Orchestra", "Vates Xen Orchestra and Fortinet FortiGate")
        d["ua"]["what"] = d["ua"]["what"].replace("Vates Xen Orchestra", "Vates Xen Orchestra і Fortinet FortiGate")
    flat = problems(draft(edit))
    assert any("en: name 'Fortinet' is not in the source" in p for p in flat)
    assert any("ua: name 'Fortinet' is not in the source" in p for p in flat)


def test_a_changed_number_is_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["en"]["what"] = d["en"]["what"].replace("10 CVEs", "12 CVEs")
    flat = problems(draft(edit))
    assert any("en: number '12' is not in the source" in p for p in flat)
    assert any("numbers differ" in p for p in flat)


def test_a_name_in_one_language_only_is_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["ua"]["what"] = d["ua"]["what"].replace(", HPE Juniper", "")
    assert any("'HPE' is in EN but not in UA" in p or "'Juniper' is in EN but not in UA" in p
               for p in problems(draft(edit)))


def test_different_cve_ids_in_en_and_ua_are_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["en"]["why"] += " CVE-2026-133275 is one of them."
        d["ua"]["why"] += " CVE-2026-133303 — одна з них."
    assert "equivalence: CVE ids differ between EN and UA" in problems(draft(edit))


# ---------------------------------------------------------------- 3. the image's "+N more" row

ALT = FIXTURE["evidence"]["image_alt"]


def test_the_overflow_row_that_adds_up_to_the_source_total_passes() -> None:
    assert "'+6 more'" in ALT["en"] and "«+6 more»" in ALT["ua"]
    assert E.image_problems(evidence()) == []


@pytest.mark.parametrize("wrong", ["+7 more", "+16 more"])
def test_an_overflow_count_that_does_not_add_up_is_still_refused(wrong: str) -> None:
    alt = {"en": ALT["en"].replace("+6 more", wrong), "ua": ALT["ua"].replace("+6 more", wrong)}
    n = wrong.split()[0][1:]
    assert E.image_problems(evidence(image_alt=alt)) == [f"en image alt text states '{n}', which the source does not",
                                                         f"ua image alt text states '{n}', which the source does not"]


def test_dropping_a_listed_id_breaks_the_sum() -> None:
    alt = {"en": ALT["en"].replace("CVE-2026-103406, ", ""), "ua": ALT["ua"].replace("CVE-2026-103406 ", "")}
    assert len(E.image_problems(evidence(image_alt=alt))) >= 1


def test_any_other_number_in_the_alt_text_is_still_checked() -> None:
    alt = {"en": ALT["en"].replace("Illustration: the", "Illustration: 6 servers and the")}
    assert E.image_problems(evidence(image_alt=alt)) == ["en image alt text states '6', which the source does not"]


def test_the_alt_label_exemption_is_unchanged() -> None:
    """The earlier fix: the renderer's own quoted labels are not names; a quoted name still is."""
    assert "'EXPLOITED'" in ALT["en"] and E.image_problems(evidence()) == []
    alt = {"en": ALT["en"].replace("'EXPLOITED'", "'EXPLOITED' by Lazarus")}
    assert E.image_problems(evidence(image_alt=alt)) == ["en image alt text names 'Lazarus', which the source does not"]
