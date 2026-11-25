"""Two editorial image corrections (25 Nov 2026).

* Inception (s:dd727fa5922c78, 347042e7abf2992c): a vishing campaign against
  SSO credentials by a data extortion group was filed as ransomware and drawn
  as a RANSOMWARE cover. Category corrected from the current rules through
  `tools.stories recategorize` (an override; items.json untouched), and a new
  `vishing_sso` scene: phone call -> SSO sign-in -> linked apps, none drawn as
  compromised.
* Nearly 2 billion logins (s:cb4cc05518cf8c, ab7215e59d15b0cd): drawn as an MFA
  key ring. New `credential_exposure` scene: an unlocked database spilling
  masked credential rows and, among them, the documents; both figures in the
  source's own form.

Routing is deliberately narrow: neighbouring real headlines (Okta's INCEPTION
leak site, Unit 42 vishing, a password-manager article, Docker Hub keys) keep
their scenes, so no other image changes.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cyberalertx.media.v4 import brief as B
from cyberalertx.media.v4.consistency import check as alt_check
from cyberalertx.media.v4.render import render_doc
from cyberalertx.pipeline import category as C
from cyberalertx.threads import editorial as E
from tests.test_editorial_v4 import story

INCEPTION_TITLE = "New Inception extortion gang launches large-scale vishing campaign"
INCEPTION_TEXT = ("A newly formed data extortion group named 'Inception' has been linked to a large-scale campaign "
                  "that targets single sign-on (SSO) credentials of multiple global brands and firms. [...]")
CREDS_TITLE = "2 млрд паролів і готові досьє на жертв лежали без захисту: що робити"
CREDS_TEXT = ("Майже 2 млрд логінів і паролів лежали у відкритому доступі — без пароля та шифрування. Серед них — "
              "близько 400 тис. документів, які фактично є готовими досьє на конкретних людей. Ймовірно, дані "
              "зібрали інфостилери — шкідливе ПЗ, яке витягує всі логіни, що використовуються на зараженому "
              "комп’ютері. Такі бази — скарб для шахраїв.")


def inception(category: str = "phishing") -> B.EditorialBrief:
    return B.build(story(INCEPTION_TITLE, INCEPTION_TEXT, key="s:dd727fa5922c78", category=category))


def credentials() -> B.EditorialBrief:
    return B.build(story(CREDS_TITLE, CREDS_TEXT, key="s:cb4cc05518cf8c", category="malware", lang="ua"))


def labels(b: B.EditorialBrief) -> list[str]:
    return [str(x) for x in render_doc(b).labels]


# ---------------------------------------------------------------- Inception: vishing -> SSO -> linked apps

@pytest.mark.parametrize("category", ["phishing", "ransomware"])
def test_inception_is_drawn_as_voice_phishing_for_sso_credentials(category: str) -> None:
    b = inception(category)
    assert b.scene == "vishing_sso" and b.confidence == "high"
    drawn = labels(b)
    assert {"VOICE PHISHING", "SSO", "Inception"} <= set(drawn)
    assert not any("RANSOM" in x.upper() for x in drawn)


def test_inception_alt_text_never_claims_access_to_every_app() -> None:
    alt = B.alt_text(inception())
    assert "single sign-on (SSO) login linked to several work apps" in alt["en"]
    assert "'Inception'" in alt["en"] and "«Inception»" in alt["ua"]
    for text in alt.values():
        assert not any(w in text.lower() for w in ("every", "all apps", "усі", "всі", "кожн", "ransom"))
    assert "кілька робочих застосунків" in alt["ua"] and "вхід через єдиний вхід" not in alt["ua"]


def test_inception_apps_are_drawn_neutral_not_compromised() -> None:
    """Only the call path and the password field use the danger colour; the linked apps never do."""
    from cyberalertx.media.v4.kit import PALETTES
    from cyberalertx.media.v4.scenes import vishing_sso as V
    b = inception()
    danger = PALETTES[b.palette].danger
    from cyberalertx.media.v4.kit import Doc
    doc = Doc(PALETTES[b.palette])
    V._app(doc, 0, 0, 0)
    V._app(doc, 0, 0, 3)
    assert danger.lower() not in "".join(doc.parts).lower()


# ---------------------------------------------------------------- 2 billion logins and 400 thousand documents

def test_credentials_are_drawn_as_an_exposed_data_set_with_both_quantities_distinct() -> None:
    b = credentials()
    assert b.scene == "credential_exposure" and b.confidence == "high"
    drawn = labels(b)
    assert "NEARLY 2 BILLION" in drawn and "LOGINS AND PASSWORDS" in drawn
    assert "ABOUT 400 THOUSAND" in drawn and "DOCUMENTS" in drawn and "AMONG THEM" in drawn
    assert {"OPEN ACCESS", "NO PASSWORD", "NO ENCRYPTION"} <= set(drawn)
    # nothing the source does not give: no other number, no hardware key, no attacker
    nums = {n for x in drawn for n in __import__("re").findall(r"\d+", x)}
    assert nums == {"2", "400"}


def test_credentials_alt_text_states_the_relationship_in_both_languages() -> None:
    alt = B.alt_text(credentials())
    assert "nearly 2 billion logins and passwords; among them, a stack of about 400 thousand documents" in alt["en"]
    assert "«майже 2 млрд логінів і паролів»; серед них — стос із близько 400 тис. документів" in alt["ua"]
    assert "key" not in alt["en"].lower()


@pytest.mark.parametrize("build", [inception, credentials])
def test_alt_text_describes_exactly_what_is_drawn(build: Any) -> None:
    b = build()
    assert alt_check(B.alt_text(b), labels(b)) == []


@pytest.mark.parametrize("build,title,text", [(inception, INCEPTION_TITLE, INCEPTION_TEXT),
                                              (credentials, CREDS_TITLE, CREDS_TEXT)])
def test_future_threads_posts_can_carry_the_new_image(build: Any, title: str, text: str) -> None:
    alt = B.alt_text(build())
    ev = E.Evidence(article_id="x", outlet="Source", headline=title, text=text, url="https://e.test/x",
                    published_at="2026-11-24T18:21:20+00:00", edition_titles=("", ""), image_alt=alt)
    assert E.image_problems(ev) == []


# ---------------------------------------------------------------- scope: no other story changes scene

@pytest.mark.parametrize("title,text,lang", [
    ("Okta Links ShinyHunters-Associated Vishing Group to New INCEPTION Data Leak Site",
     "A threat cluster previously assessed to be affiliated with the ShinyHunters extortion crew may have rebranded "
     "under a new name called INCEPTION. The cluster is characterized by the use of voice phishing (aka vishing) "
     "attacks to trick targets into entering credentials in phishing pages.", "en"),
    ("Com-Affiliated Hackers Hijack Cloud Accounts via Vishing for Data Theft and Extortion",
     "Unit 42 has responded to numerous waves of vishing attacks that have led to data theft and extortion attempts.",
     "en"),
    ("Okta warns of SSO phishing kits", "Attackers use fake pages to steal single sign-on (SSO) credentials.", "en"),
    ("Still tracking company passwords in spreadsheets? You're flying blind.",
     "Tracking company passwords in spreadsheets can leave IT administrators unaware of weak credentials.", "en"),
    ("Cloud keys leaked in Docker Hub images are stolen within seconds",
     "Credentials and access secrets exposed in public Docker Hub images are being extracted by attackers.", "en"),
    ("Хакери викрали паролі клієнтів магазину", "Зловмисники отримали доступ до бази паролів.", "ua"),
])
def test_neighbouring_stories_keep_their_scenes(title: str, text: str, lang: str) -> None:
    b = B.build(story(title, text, category="phishing", lang=lang))
    assert b.scene not in ("vishing_sso", "credential_exposure"), b.scene


# ---------------------------------------------------------------- category correction (an override, not an edit)

def _data(tmp_path: Path) -> Path:
    from cyberalertx.models import NewsItem
    from datetime import datetime, timezone
    it = NewsItem(title=INCEPTION_TITLE, source="BleepingComputer", url="https://e.test/i",
                  published_at=datetime(2026, 11, 24, 18, 21, tzinfo=timezone.utc), raw_content=INCEPTION_TEXT,
                  language="en", category="ransomware")
    d = tmp_path / "data"
    (d / "stories").mkdir(parents=True)
    (d / "items.json").write_text(json.dumps({"items": [{"fingerprint": it.fingerprint, **it.to_storage_dict()}]}),
                                  encoding="utf-8")
    return d


def test_recategorize_is_a_dry_run_until_applied_and_never_edits_items_json(tmp_path: Path,
                                                                            capsys: pytest.CaptureFixture[str]) -> None:
    from cyberalertx.storage.json_store import JsonNewsStore
    from cyberalertx.tools import stories as T
    d = _data(tmp_path)
    fp = json.loads((d / "items.json").read_text())["items"][0]["fingerprint"]
    before = (d / "items.json").read_bytes()
    assert T.main(["--data-dir", str(d), "recategorize", fp, "--reason", "vishing, not ransomware"]) == 0
    assert "dry run" in capsys.readouterr().out and not (d / "stories" / C.CATEGORY_OVERRIDES).exists()
    assert T.main(["--data-dir", str(d), "recategorize", fp, "--reason", "vishing, not ransomware", "--apply"]) == 0
    entry = C.load_category_overrides(d / "stories" / C.CATEGORY_OVERRIDES)[fp]
    assert entry["category"] == "phishing" and entry["previous"] == "ransomware"
    assert (d / "items.json").read_bytes() == before                     # the record file itself is untouched
    item = JsonNewsStore(d / "items.json").all()[0]
    assert item.editorial_category == "phishing"                           # what every reader is shown
    assert item.category == "ransomware"                                   # story identity input: unchanged
    capsys.readouterr()
    assert T.main(["--data-dir", str(d), "recategorize", fp, "--reason", "again", "--apply"]) == 0
    assert "nothing to correct" in capsys.readouterr().out


def test_an_ingest_process_holding_the_old_category_cannot_undo_the_correction(tmp_path: Path) -> None:
    """The long-running ingest service rewrites items.json from memory; the
    correction is applied again on every load, so it survives that rewrite."""
    from cyberalertx.storage.json_store import JsonNewsStore
    d = _data(tmp_path)
    old = JsonNewsStore(d / "items.json")                                # loaded before the correction
    fp = old.all()[0].fingerprint
    C.save_category_override(d / "stories" / C.CATEGORY_OVERRIDES, fp, "phishing", "ransomware", "test")
    old._flush()                                                         # it writes its stale copy back
    assert json.loads((d / "items.json").read_text())["items"][0]["category"] == "ransomware"
    item = JsonNewsStore(d / "items.json").all()[0]
    assert item.editorial_category == "phishing" and item.category == "ransomware"


def test_an_unknown_category_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        C.save_category_override(tmp_path / "o.json", "x", "not-a-category", "other", "test")
    (tmp_path / "bad.json").write_text(json.dumps({"overrides": {"x": {"category": "nonsense"}}}))
    assert C.load_category_overrides(tmp_path / "bad.json") == {}


def test_the_editorial_category_reaches_the_image_brief_and_the_stored_one_stays() -> None:
    s = story(INCEPTION_TITLE, INCEPTION_TEXT, key="s:dd727fa5922c78", category="ransomware")
    s.anchor.editorial_category = "phishing"
    b = B.build(s)
    assert b.category == "phishing" and s.anchor.category == "ransomware"
    assert b.scene == "vishing_sso"
