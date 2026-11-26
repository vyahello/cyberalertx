"""Per-edition illustrations: the UA image of a story reads Ukrainian (26 Nov 2026).

The Ukrainian Drupal article showed an image reading "Advisory", "EXPLOITED",
"CRITICAL", "+1 more". One story, one set of visual facts, one composition;
only the renderer's own words change (media/v4/labels.py). Story text (names,
CVE ids, figures) is identical in both. English images are byte-identical to
before (inputs hash unchanged, glyph table only extended). Text-free artwork
shares one file. A Ukrainian page never shows English renderer words: without
a UA variant it shows no image.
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
]


def build(name: str) -> B.EditorialBrief:
    _, title, body, cat, scene = next(f for f in FIXTURES if f[0] == name)
    b = B.build(story(title, body, key=f"s:{name}", category=cat))
    assert b.scene == scene, b.scene
    return b


def labels(b: B.EditorialBrief) -> list[str]:
    return render_doc(b).labels


IDS = [f[0] for f in FIXTURES]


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
    assert tags(de) == tags(du) and de.focus == du.focus and len(de.labels) == len(du.labels)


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
    assert "Каталог вразливостей, які вже експлуатують" in ua and "+6 ще" in ua and ua.count("додано") == 4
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
    for lab in names:
        assert lab in ua, f"{lab!r} (a name) changed in the UA image"
    def cves(xs: list[str]) -> list[str]:
        return sorted(c for x in xs for c in re.findall(r"CVE-\d{4}-\d{4,7}", x))

    def nums(xs: list[str]) -> list[str]:
        return sorted(re.sub(r"[.,]", "", n) for x in xs for n in re.findall(r"\d+(?:[.,]\d+)*", x))
    assert cves(en) == cves(ua) and nums(en) == nums(ua)


@pytest.mark.parametrize("name", IDS)
def test_no_english_renderer_word_on_a_ukrainian_image(name: str) -> None:
    b = build(name)
    ua = labels(b.for_locale("ua"))
    assert L.english_words(ua, b.entities) == []
    assert not [lab for lab in ua if lab in L.UA], "a dictionary key was drawn untranslated"


@pytest.mark.parametrize("name", IDS)
def test_ukrainian_text_stays_inside_the_frame(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every text run of the UA image (badges, headings, captions) fits the 1600x900 frame."""
    runs: list[tuple[str, float, float]] = []
    real = T.text_path

    def spy(s: str, x: float, y: float, size: float, **kw: Any) -> tuple[str, float]:
        svg, w = real(s, x, y, size, **kw)
        anchor = kw.get("anchor", "start")
        x0 = x - w if anchor == "end" else x - w / 2 if anchor == "middle" else x
        runs.append((s, x0, x0 + w))
        return svg, w
    monkeypatch.setattr(T, "text_path", spy)
    render_doc(build(name).for_locale("ua"))
    for s, x0, x1 in runs:
        assert x0 >= -1 and x1 <= 1601, f"{s!r} spans {x0:.0f}..{x1:.0f}"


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
    assert en and len(ua) == len(en)                                    # same composition, same text runs
    assert overlaps(ua) <= overlaps(en)


# ---------------------------------------------------------------- the dictionary

def test_a_missing_label_fails_loudly() -> None:
    with pytest.raises(L.MissingLabel):
        L.tr("SOMETHING NEW", "ua")
    assert L.tr("SOMETHING NEW", "en") == "SOMETHING NEW"
    assert L.tr("+3 more", "ua") == "+3 ще" and L.tr("SSO", "ua") == "SSO"


def test_figures_keep_their_number_and_change_only_the_unit() -> None:
    assert L.figure("~37.6M+", "ua") == "~37,6 млн+" and L.figure("$2.5M", "ua") == "$2,5 млн"
    assert L.figure("40,000", "ua") == "40,000" and L.figure("$2.5M", "en") == "$2.5M"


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


def test_a_scene_without_ukrainian_words_gets_no_twin(tmp_path: Path) -> None:
    st = story("Police arrest ransomware gang members in Kyiv", "Police arrested five suspects.", key="s:pol",
               category="ransomware")
    plan = plan_for(st, V4)
    if L.is_localized(plan.brief.scene):
        pytest.skip(f"{plan.brief.scene} is localized")
    en = MediaAsset(asset_id="illus:s:pol", story_key="s:pol", asset_type="editorial_illustration",
                    status="validated", generation_model=V4)
    assert engine.localize_variant(MediaStore(tmp_path), st, plan, en) == "not localized"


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
