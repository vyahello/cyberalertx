"""The DWP image (Dec 2026) and the React2Keys Ukrainian image.

`s:2bc9c713368d0d` ("UK probes suspected AI-powered cyberattack on pensions
department") was drawn by `ai_offensive_tool`, a scene for a named AI pentest
tool, so it read "AI PENTEST TOOL ... used to break into corporate networks":
none of it in the source. A public body hit by an attack the headline only
suspects was AI-assisted now gets its own text-light scene; nothing else moves.

`s:8f2478778e5643` drew "AI-powered React2Keys" in the Ukrainian image too: the
name stays, the description is Ukrainian ("React2Keys на основі ШІ").
"""
from __future__ import annotations

from pathlib import Path

import pytest

from cyberalertx.media import engine
from cyberalertx.media.assets import MediaAsset, MediaStore
from cyberalertx.media.renderer import V4, plan_for
from cyberalertx.media.renderer import render as render_plan
from cyberalertx.media.v4 import brief as B
from cyberalertx.media.v4 import labels as L
from cyberalertx.media.v4.consistency import check_brief
from cyberalertx.media.v4.render import render_doc
from tests.test_editorial_v4 import story

DWP = ("UK probes suspected AI-powered cyberattack on pensions department",
       "The Department for Work and Pensions (DWP) in the UK was compromised last week in a cyberattack that likely "
       "relied on artificial intelligence tools.")
REACT = ("AI-powered React2Keys campaign steals secrets from 400 organizations",
         'An automated AI-powered credential theft campaign dubbed "React2Keys" has stolen over 50,000 credentials '
         "from 19,000 hosts across 400 organizations.")


def brief(title: str, body: str, cat: str = "other", key: str = "s:t") -> B.EditorialBrief:
    return B.build(story(title, body, key=key, category=cat))


def test_the_dwp_story_gets_the_public_body_scene() -> None:
    b = brief(*DWP, key="s:dwp")
    assert b.scene == "ai_assisted_attack"
    en, ua = render_doc(b).labels, render_doc(b.for_locale("ua")).labels
    assert en == ["SUSPECTED AI-ASSISTED ATTACK", "DWP"]
    assert ua == ["ЙМОВІРНА АТАКА З ВИКОРИСТАННЯМ ШІ", "DWP"]
    alt = B.alt_text(b)
    assert check_brief(b, en) == [] and check_brief(b.for_locale("ua"), ua) == []
    for loc in ("en", "ua"):
        for unsupported in ("pentest", "corporate", "пентест", "корпоратив", "stolen", "викрад", "personal data"):
            assert unsupported not in alt[loc].lower(), (loc, unsupported)
    assert "compromised" in alt["en"] and "злому" in B.alt_text(b.for_locale("ua"))["ua"]


@pytest.mark.parametrize("title,body,why", [
    ("Canada says AI-driven attack breached its export permit system",
     "Canada's federal government took its new export controls permit system offline after an AI-driven attack.",
     "stated, not suspected"),
    ("Switzerland Confirms AI-Assisted Cyberattacks Breached Critical Infrastructure Operators",
     "The country's cybersecurity agency said three operators were breached in AI-assisted attacks.",
     "confirmed, not suspected"),
    ("Hackers Compromise 24 Check Point Management Servers in Suspected AI-Driven Attack Campaign",
     "Organizations in the financial services, energy, government sectors were hit.", "no public body as the target"),
    ("FBI warns attackers use ARTEX AI pentest tool to break into corporate networks",
     "The FBI warned that attackers use ARTEX, an AI-powered penetration testing framework.", "a named offensive tool"),
])
def test_other_ai_stories_keep_their_scene(title: str, body: str, why: str) -> None:
    assert brief(title, body).scene != "ai_assisted_attack", why


def test_an_uncompromised_body_shows_no_breach_mark() -> None:
    b = brief("Ministry investigates suspected AI-assisted attack on its portal",
              "The Ministry of Finance (MOF) is investigating a suspected AI-assisted attack on its online portal.")
    assert b.scene == "ai_assisted_attack"
    alt = B.alt_text(b)["en"]
    assert "compromised" not in alt and "'MOF'" in alt


def test_the_ukrainian_image_describes_an_ai_modifier_in_ukrainian() -> None:
    assert L.name("AI-powered React2Keys", "ua") == "React2Keys на основі ШІ"
    assert L.name("AI-driven React2Keys", "ua") == "React2Keys на основі ШІ"
    assert L.name("AI-assisted Foo", "ua") == "Foo з використанням ШІ"
    assert L.name("AI-powered React2Keys", "en") == "AI-powered React2Keys"      # English artwork unchanged
    assert L.name("React2Keys", "ua") == "React2Keys"
    b = brief(*REACT, cat="malware", key="s:r2k")
    ua = render_doc(b.for_locale("ua")).labels
    assert "React2Keys на основі ШІ" in ua and not any("AI-powered" in x for x in ua)
    assert "AI-powered React2Keys" in render_doc(b).labels
    assert "«React2Keys на основі ШІ»" in B.alt_text(b.for_locale("ua"))["ua"]


def test_localize_force_redraws_one_ua_image_and_keeps_its_old_file(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    st = story(*REACT, key="s:r2k", category="malware")
    plan = plan_for(st, V4)
    en = MediaAsset(asset_id=f"illus:{st.key}", story_key=st.key, asset_type="editorial_illustration", locale="en",
                    status="validated", generation_model=V4, content_hash=plan.inputs_hash,
                    members=[m.fingerprint for m in st.members])
    sha, *_ = store.save_bytes(render_plan(plan), declared_mime="image/svg+xml")
    en.storage_key = f"{sha}.svg"
    store.put(en)
    assert engine.localize_variant(store, st, plan, en) == "created"
    ua = store.get(f"illus:{st.key}:ua")
    assert ua is not None
    # an old file (as drawn before the Ukrainian descriptor) stands in for the published one
    old_svg = render_plan(plan).replace(b"</svg>", b"<!-- old --></svg>", 1)
    old_sha, *_ = store.save_bytes(old_svg, declared_mime="image/svg+xml")
    ua.storage_key = f"{old_sha}.svg"
    store.put(ua)
    assert engine.localize_variant(store, st, plan, en) == "current"          # not redrawn without --force
    assert engine.localize_variant(store, st, plan, en, dry_run=True, force=True) == "dry run"
    assert store.get(f"illus:{st.key}:ua").storage_key == f"{old_sha}.svg"     # dry run writes nothing
    assert engine.localize_variant(store, st, plan, en, force=True) == "updated"
    new = store.get(f"illus:{st.key}:ua")
    assert new.asset_id == f"illus:{st.key}:ua" and new.storage_key != f"{old_sha}.svg"
    assert f"{old_sha}.svg" in new.previous_storage_keys                       # the old URL keeps working
    assert (store.files / f"{old_sha}.svg").exists()
