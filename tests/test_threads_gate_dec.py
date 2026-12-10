"""Threads editorial gate: four legitimate posts refused, 6-10 Dec 2026 (O101).

The fixture is the evidence and the draft of each story exactly as production
held them (each rebuilt evidence digest matches the stored one). Three causes:

1. 'Australian' (s:c91bdca57005f2): the UA post writes «австралійської», but the
   table of established Ukrainian forms had the country and not its adjective.
2. 'Cybersecurity', 'Infrastructure', 'Agency' (s:fb4ee85fdeed34): the writer
   declared 'CISA (US Cybersecurity and Infrastructure Security Agency)' /
   'CISA (Агентство з кібербезпеки та безпеки інфраструктури США)' as one pair,
   and the posts write the two halves apart ("CISA, the US ..."), so neither
   half was found.
3. Image alt text. 'DIN' (s:7ae9d90ca72382) is the scene's "DIN rail", a word
   the media checks already treat as plain. '2' (s:53ac84f652fb05) is the UA
   image's overflow row «і ще 2» (the O100 wording, which replaced «+2 more»).

The negative tests keep the real checks: a nationality the UA post drops, a
half the UA post does not carry, a pair whose halves do not match, a place the
source does not name, and a wrong overflow count are still refused.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

import pytest

from cyberalertx.threads import editorial as E

FIXTURE: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "threads_gate_2026_12.json").read_text(encoding="utf-8"))
MONASH, CISA, SIEMENS, KEV = "s:c91bdca57005f2", "s:fb4ee85fdeed34", "s:7ae9d90ca72382", "s:53ac84f652fb05"


def evidence(story: str, **over: Any) -> E.Evidence:
    raw = {**FIXTURE[story]["evidence"], **over}
    return E.Evidence(**{**raw, "edition_titles": tuple(raw["edition_titles"])})


def draft(story: str, edit: Callable[[dict[str, Any]], None] | None = None) -> E.DraftResponse:
    d = copy.deepcopy(FIXTURE[story]["draft"])
    if edit:
        edit(d)
    return E.DraftResponse.model_validate(d)


def problems(story: str, edit: Callable[[dict[str, Any]], None] | None = None, **over: Any) -> list[str]:
    return E.check(draft(story, edit), evidence(story, **over)).flat()


@pytest.mark.parametrize("story", [MONASH, CISA, SIEMENS, KEV])
def test_the_evidence_is_the_one_production_checked(story: str) -> None:
    assert evidence(story).digest() == FIXTURE[story]["digest"]


@pytest.mark.parametrize("story", [MONASH, CISA, SIEMENS, KEV])
def test_the_refused_posts_now_pass_every_gate(story: str) -> None:
    review = E.check(draft(story), evidence(story))
    assert review.flat() == [] and review.publishable


# ---------------------------------------------------------------- 1. nationality adjectives

def test_a_nationality_the_ua_post_drops_is_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["ua"]["hook"] = d["ua"]["hook"].replace("австралійської ", "")
    assert any("'Australian' is in EN but not in UA" in p for p in problems(MONASH, edit))


def test_a_different_nationality_in_ua_is_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["ua"]["hook"] = d["ua"]["hook"].replace("австралійської", "канадської")
    assert any("'Australian' is in EN but not in UA" in p for p in problems(MONASH, edit))


# ---------------------------------------------------------------- 2. "short (full)" pairs

def test_each_half_of_an_abbreviated_pair_is_a_pair() -> None:
    names = draft(CISA).names
    pairs = E._declared_pairs(names)
    assert ("CISA", "CISA") in pairs
    assert ("US Cybersecurity and Infrastructure Security Agency",
            "Агентство з кібербезпеки та безпеки інфраструктури США") in pairs


def test_a_full_name_the_ua_post_drops_is_still_refused() -> None:
    def edit(d: dict[str, Any]) -> None:
        d["ua"]["what"] = d["ua"]["what"].replace(", Агентство з кібербезпеки та безпеки інфраструктури США,", "")
    found = problems(CISA, edit)
    assert any("'Agency' is in EN but not in UA" in p for p in found)


def test_a_pair_whose_halves_do_not_match_is_not_split() -> None:
    from cyberalertx.threads.editorial import _declared_pairs

    class N:
        en, ua = "CISA (US Cybersecurity and Infrastructure Security Agency)", "Агентство кібербезпеки США"
    assert _declared_pairs([N()]) == [(N.en, N.ua)]


# ---------------------------------------------------------------- 3. image alt text

def test_a_scene_word_is_not_a_name_but_a_place_still_is() -> None:
    ev = evidence(SIEMENS)
    assert E.image_problems(ev) == []
    alt = {loc: a.replace("on a DIN rail", "on a DIN rail in the UAE") for loc, a in ev.image_alt.items()}
    assert E.image_problems(evidence(SIEMENS, image_alt=alt)) == \
        ["en image alt text names 'UAE', which the source does not"]


def test_a_name_the_source_does_not_give_is_still_refused() -> None:
    ev = evidence(SIEMENS)
    alt = {loc: a.replace("on a DIN rail", "on a Rockwell DIN rail") for loc, a in ev.image_alt.items()}
    assert E.image_problems(evidence(SIEMENS, image_alt=alt)) == \
        ["en image alt text names 'Rockwell', which the source does not"]


def test_the_ua_overflow_row_that_adds_up_passes() -> None:
    ev = evidence(KEV)
    assert "«і ще 2»" in ev.image_alt["ua"] and E.image_problems(ev) == []


@pytest.mark.parametrize("wrong", ["3", "12"])
def test_a_ua_overflow_count_that_does_not_add_up_is_still_refused(wrong: str) -> None:
    ev = evidence(KEV)
    alt = {**ev.image_alt, "ua": ev.image_alt["ua"].replace("«і ще 2»", f"«і ще {wrong}»")}
    assert E.image_problems(evidence(KEV, image_alt=alt)) == \
        [f"ua image alt text states '{wrong}', which the source does not"]
