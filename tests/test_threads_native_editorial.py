"""Native-language Threads editorial standard (2 Dec 2026).

The writer prompt asks for posts that read as written by a Ukrainian (and an
English) security editor, not as a translation, with the facts ordered for the
kind of story. The gates are not relaxed: every factual, evidence and EN/UA
check stays, and new checks catch the defects found in an audit of 33 stored
drafts (a generic moral, remarks about the source text, reassurance no source
gives, Ukrainian calques, an English descriptor left in the Ukrainian post).

RabbitMQ and React2Keys are the regression examples; the audit's real
defective drafts are the negative cases.
"""
from __future__ import annotations

import copy
import re
from typing import Any

import pytest

from cyberalertx.threads import editorial as E
from cyberalertx.threads.format import TEXT_LIMIT, threads_length

# ------------------------------------------------------------------ evidence (source excerpts)

RABBIT = E.Evidence(
    article_id="5ece0a54bb2e2a81", outlet="The Hacker News",
    headline="Critical RabbitMQ OAuth2 Flaw Could Grant Admin Access Without Credentials",
    text=("A critical vulnerability in the RabbitMQ message broker allows anyone who can reach the management port "
          "to mint privileged access tokens without credentials on deployments that use the management plugin's "
          "OAuth2 login. The maintainers disclosed the flaw late last week, and fixed releases 4.4.1 and 4.3.8 have "
          "been available since November 16. The flaw is tracked as GHSA-cfvg-5q96-8mhm."),
    url="https://thehackernews.com/2026/11/critical-rabbitmq-oauth2-flaw-could.html",
    published_at="2026-11-30T09:00:00+00:00",
    edition_titles=("Critical RabbitMQ flaw lets anyone reaching the management port mint admin tokens",
                    "Критична вразливість RabbitMQ дає змогу створювати адмінські токени без облікових даних"),
    image_alt={"en": "Illustration: a security advisory for RabbitMQ, marked 'PATCH AVAILABLE'.",
               "ua": "Ілюстрація: попередження про безпеку для RabbitMQ з позначкою «Є ВИПРАВЛЕННЯ»."},
)
RABBIT_DRAFT: dict[str, Any] = {
    "status": "patch_available",
    "en": {"hook": "Anyone who can reach RabbitMQ's management port can mint privileged access tokens.",
           "what": "The critical flaw, GHSA-cfvg-5q96-8mhm, affects deployments that use the management plugin's "
                   "OAuth2 login. Fixed releases 4.4.1 and 4.3.8 have been available since November 16.",
           "why": "No credentials are needed, so exposure comes down to who can reach the management port.",
           "advice": ""},
    "ua": {"hook": "Щоб отримати привілейовані токени доступу RabbitMQ, достатньо дістатися порту керування.",
           "what": "Критична вразливість GHSA-cfvg-5q96-8mhm стосується розгортань із входом через OAuth2 у плагіні "
                   "керування. Виправлення вийшло у версіях 4.4.1 і 4.3.8 ще 16 листопада.",
           "why": "Облікові дані не потрібні, тож під загрозою ті, чий порт керування доступний з мережі.",
           "advice": ""},
    "facts": [{"claim_en": "anyone who reaches the management port can mint privileged tokens",
               "claim_ua": "достатньо доступу до порту керування",
               "quote": "allows anyone who can reach the management port to mint privileged access tokens without "
                        "credentials"},
              {"claim_en": "fixed in 4.4.1 and 4.3.8", "claim_ua": "виправлено у 4.4.1 і 4.3.8",
               "quote": "fixed releases 4.4.1 and 4.3.8 have been available since November 16"}],
    "names": [{"en": "RabbitMQ", "ua": "RabbitMQ"}, {"en": "OAuth2", "ua": "OAuth2"},
              {"en": "GHSA-cfvg-5q96-8mhm", "ua": "GHSA-cfvg-5q96-8mhm"}],
}

REACT = E.Evidence(
    article_id="e523f01cbecc3cd8", outlet="BleepingComputer",
    headline="AI-powered React2Keys campaign steals secrets from 400 organizations",
    text=('An automated AI-powered credential theft campaign dubbed "React2Keys" has stolen over 50,000 '
          "credentials from 19,000 hosts across 400 organizations."),
    url="https://www.bleepingcomputer.com/news/security/ai-powered-react2keys-campaign-steals-secrets/",
    published_at="2026-12-01T10:00:00+00:00",
    edition_titles=("AI-powered React2Keys campaign steals secrets from 400 organizations",
                    "Кампанія React2Keys на основі ШІ викрала секрети 400 організацій"),
    image_alt={"en": "Illustration: an editorial cover reading 'AI-powered React2Keys' under the heading 'REPORT'.",
               "ua": "Ілюстрація: редакційна обкладинка з написом «React2Keys на основі ШІ» під заголовком «ЗВІТ»."},
)
REACT_DRAFT: dict[str, Any] = {
    "status": "confirmed_incident",
    "en": {"hook": "Over 50,000 credentials stolen from 19,000 hosts across 400 organizations.",
           "what": "React2Keys, an automated credential theft campaign that uses AI, is behind the thefts.",
           "why": "The stolen data is secrets and credentials, and it spans 400 organizations rather than a single "
                  "victim.",
           "advice": ""},
    "ua": {"hook": "Понад 50 000 облікових даних викрадено з 19 000 хостів у 400 організаціях.",
           "what": "За крадіжкою стоїть React2Keys — автоматизована кампанія на основі ШІ.",
           "why": "Зловмисники забирають секрети й облікові дані, і йдеться про 400 організацій, а не про одну "
                  "жертву.",
           "advice": ""},
    "facts": [{"claim_en": "over 50,000 credentials from 19,000 hosts across 400 organizations",
               "claim_ua": "понад 50 000 облікових даних з 19 000 хостів у 400 організаціях",
               "quote": "has stolen over 50,000 credentials from 19,000 hosts across 400 organizations"}],
    "names": [{"en": "React2Keys", "ua": "React2Keys"}],
}


def resp(base: dict[str, Any], **changes: Any) -> E.DraftResponse:
    d = copy.deepcopy(base)
    for path, value in changes.items():
        node = d
        keys = path.split("__")
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = value
    return E.DraftResponse.model_validate(d)


def flat(review: E.Review) -> str:
    return " | ".join(review.flat())


# ------------------------------------------------------------------ the regression examples pass the full gate

@pytest.mark.parametrize("ev,base", [(RABBIT, RABBIT_DRAFT), (REACT, REACT_DRAFT)], ids=["rabbitmq", "react2keys"])
def test_natural_posts_pass_every_gate(ev: E.Evidence, base: dict[str, Any]) -> None:
    r = E.check(resp(base), ev)
    assert r.publishable, flat(r)
    for gate, floor in E.GATES.items():
        assert r.scores[gate] >= floor, gate
    for loc in ("en", "ua"):
        text = E.compose(resp(base), loc, outlet=ev.outlet, url=f"https://cyberalertx.com/{loc}/threat/{ev.article_id}")
        assert threads_length(text) <= TEXT_LIMIT
        assert text.endswith(f"https://cyberalertx.com/{loc}/threat/{ev.article_id}")     # the link stays whole


def test_numbers_ids_versions_and_names_survive_in_both_languages() -> None:
    d = resp(RABBIT_DRAFT)
    for loc in ("en", "ua"):
        body = " ".join(E._parts(getattr(d, loc)))
        for token in ("GHSA-cfvg-5q96-8mhm", "4.4.1", "4.3.8", "RabbitMQ", "16"):
            assert token in body, (loc, token)
    r = resp(REACT_DRAFT)
    for loc in ("en", "ua"):
        body = re.sub(r"(?<=\d)[ , ](?=\d{3})", "", " ".join(E._parts(getattr(r, loc))))
        for token in ("50000", "19000", "400", "React2Keys"):
            assert token in body, (loc, token)


def test_the_ukrainian_post_keeps_the_name_and_describes_it_in_ukrainian() -> None:
    bad = resp(REACT_DRAFT, ua__what="За крадіжкою стоїть AI-powered React2Keys — автоматизована кампанія.")
    assert "English descriptor 'AI-powered'" in flat(E.check(bad, REACT))
    assert "AI-powered" not in " ".join(E._parts(resp(REACT_DRAFT).ua))


def test_dropping_a_version_still_fails_equivalence() -> None:
    r = E.check(resp(RABBIT_DRAFT, ua__what="Критична вразливість GHSA-cfvg-5q96-8mhm стосується розгортань із входом "
                                             "через OAuth2. Виправлення вийшло у версії 4.4.1 ще 16 листопада."), RABBIT)
    assert not r.publishable and r.problems["equivalence"], flat(r)


def test_a_number_the_source_does_not_give_still_fails() -> None:
    r = E.check(resp(REACT_DRAFT, en__hook="Over 60,000 credentials stolen from 19,000 hosts across 400 organizations.",
                     ua__hook="Понад 60 000 облікових даних викрадено з 19 000 хостів у 400 організаціях."), REACT)
    assert not r.publishable and r.problems["accuracy"], flat(r)


# ------------------------------------------------------------------ the audit's real defects are caught

def test_the_calqued_rabbitmq_draft_is_rewritten() -> None:
    """Stored 26 Nov: «Виправлені випуски: 4.4.1 і 4.3.8» (a calque of "Fixed releases")."""
    bad = resp(RABBIT_DRAFT, ua__what="Критична вразливість RabbitMQ GHSA-cfvg-5q96-8mhm стосується розгортань із "
                                      "входом через OAuth2 у плагіні керування. Виправлені випуски: 4.4.1 і 4.3.8, "
                                      "з 16 листопада.")
    r = E.check(bad, RABBIT)
    assert not r.publishable and "calque 'Виправлені випуски'" in flat(r)


@pytest.mark.parametrize("phrase,fix", [
    ("Зловмисники проексплуатували кілька вразливостей.", "використали"),
    ("Дана вразливість стосується OAuth2.", "цей"),
    ("Вразливість являє собою обхід автентифікації.", "є"),
    ("RabbitMQ в якості брокера повідомлень уразливий.", "як"),
])
def test_ukrainian_calques_are_named_with_their_fix(phrase: str, fix: str) -> None:
    r = E.check(resp(RABBIT_DRAFT, ua__why=phrase), RABBIT)
    assert not r.publishable and any("calque" in x and fix in x for x in r.problems["form"]), flat(r)


def test_data_is_not_the_calque() -> None:
    """«дані» (data) and «даних» are ordinary words, not «даний» (this)."""
    r = E.check(resp(RABBIT_DRAFT, ua__why="Облікові дані не потрібні, тож під загрозою ті, чий порт керування "
                                            "доступний з мережі."), RABBIT)
    assert not any("calque" in x for x in r.problems["form"]), flat(r)


@pytest.mark.parametrize("phrase,fix", [("Зловмисники проексплуатували кілька вразливостей.", "використали")])
def test_the_audit_calque_is_caught(phrase: str, fix: str) -> None:
    r = E.check(resp(RABBIT_DRAFT, ua__why=phrase), RABBIT)
    assert any("calque" in x and fix in x for x in r.problems["form"]), flat(r)


def test_reassurance_the_source_does_not_give_fails_integrity() -> None:
    """Stored 26 Nov (BIG-IP): "customers still have time to patch" / «клієнти ще мають час»."""
    r = E.check(resp(RABBIT_DRAFT, en__why="With no reported exploitation, customers still have time to patch.",
                     ua__why="Поки про атаки не повідомляють, клієнти ще мають час оновитися."), RABBIT)
    assert not r.publishable and len(r.problems["integrity"]) == 2, flat(r)


def test_a_remark_about_the_source_text_is_rejected() -> None:
    """Stored 26 Nov (Cloud One): "The available text does not describe the method or the scope." """
    r = E.check(resp(REACT_DRAFT, en__why="The available text does not describe the method or the scope.",
                     ua__why="Спосіб і масштаб у доступному тексті не описано."), REACT)
    assert not r.publishable and sum("remark about the source text" in x for x in r.problems["form"]) == 2


@pytest.mark.parametrize("en,ua", [
    ("The theft highlights the importance of protecting secrets.", "Крадіжка підкреслює важливість захисту секретів."),
    ("It is important to stay vigilant against such campaigns.", "Важливо пам'ятати про такі кампанії."),
])
def test_a_generic_moral_is_rejected_in_both_languages(en: str, ua: str) -> None:
    r = E.check(resp(REACT_DRAFT, en__why=en, ua__why=ua), REACT)
    assert not r.publishable and sum("generic conclusion" in x for x in r.problems["form"]) == 2, flat(r)


def test_plain_uncertainty_is_still_allowed() -> None:
    """Saying what is not known is right; only remarks about "the available text" are not."""
    r = E.check(resp(REACT_DRAFT, en__why="BleepingComputer does not say how the 400 organizations were chosen.",
                     ua__why="BleepingComputer не уточнює, як обирали ці 400 організацій."),
                REACT)
    assert not any("remark" in x or "generic" in x for x in r.problems["form"]), flat(r)


# ------------------------------------------------------------------ the prompt and the gates

def test_the_prompt_sets_the_native_standard_without_dropping_a_rule() -> None:
    s = E.SYSTEM
    for rule in ("FACTUAL RULES (strict):", "Every number, name, product, CVE id and status must come from SOURCE",
                 "A claim by attackers or an investigation into claims is NOT a confirmed breach",
                 "No relative time words", "Keep the image consistent", "never invent antivirus scans".lower()):
        assert rule.lower() in s.lower(), rule
    for standard in ("UKRAINIAN:", "ENGLISH:", "vulnerability:", "breach or incident:", "malware or campaign:",
                     "policy or official guidance:", "Виправлення вийшло у версіях 4.4.1 і 4.3.8",
                     "never a lesson or moral", "React2Keys — кампанія на основі ШІ"):
        assert standard in s, standard


def test_no_gate_floor_was_lowered_and_stored_drafts_are_rechecked_once() -> None:
    assert E.GATES == {"factual_accuracy": 5, "evidence_integrity": 5, "en_ua_equivalence": 5, "technical_clarity": 4,
                       "readability": 4, "editorial_value": 4, "overall": 4, "image_relevance": 5}
    assert E.CHECKS_VERSION == "2026-12-02.1"
