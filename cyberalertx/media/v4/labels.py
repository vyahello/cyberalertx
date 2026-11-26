"""The renderer's own words, in English and Ukrainian.

V4.1 illustrations set some text themselves: headings ("SECURITY ADVISORY"),
status badges ("EXPLOITED"), severity ("CRITICAL"), units ("records"), the
"+N more" row. Everything else an image shows comes from the story and is
never translated: product, company and group names, CVE ids, figures, domains,
code. One story, one set of visual facts, one composition; only these words
change between the EN and the UA image.

`tr(label, locale)` is strict: a scene that asks for a label this table does
not know raises, so a missing translation is a failing test, never English on a
Ukrainian image. Only scenes listed in `LOCALIZED_SCENES` are drawn in
Ukrainian; any other scene has no UA image yet and the Ukrainian edition falls
back (assets.illustration_for_member).
"""
from __future__ import annotations

import re
from typing import Iterable

#: Scenes whose every renderer-owned word goes through `tr`.
LOCALIZED_SCENES = frozenset({"vuln_advisory", "dossier", "breach_notice", "malware_campaign", "vishing_sso",
                              "credential_phish", "ransomware_impact", "third_party_script", "governance"})

#: English label -> Ukrainian. Uppercase labels stay uppercase (compact badges);
#: sentence-case labels stay sentence case.
UA: dict[str, str] = {
    # vulnerability advisories and status badges (same words as the UA site's evidence states)
    "SECURITY ADVISORY": "БЮЛЕТЕНЬ БЕЗПЕКИ",
    "ADVISORY": "ПОПЕРЕДЖЕННЯ",
    "Advisory": "Попередження",
    "EXPLOITED": "ЕКСПЛУАТАЦІЮ ПІДТВЕРДЖЕНО",
    "SUSPECTED EXPLOITATION": "ЙМОВІРНА ЕКСПЛУАТАЦІЯ",
    "PROOF OF CONCEPT": "Є ДОКАЗ КОНЦЕПЦІЇ",
    "PATCH AVAILABLE": "Є ВИПРАВЛЕННЯ",
    "PATCHING URGED": "ТЕРМІНОВО ОНОВІТЬ",
    "DISCLOSED": "ОПРИЛЮДНЕНО",
    "CRITICAL": "КРИТИЧНИЙ",
    "HIGH": "ВИСОКИЙ",
    "MEDIUM": "СЕРЕДНІЙ",
    "LOW": "НИЗЬКИЙ",
    "FIXED IN": "ВИПРАВЛЕНО У",
    "flaws": "вразливостей",
    "flaws fixed": "вразливостей виправлено",
    "added": "додано",
    "Known Exploited Vulnerabilities catalog": "Каталог вразливостей, які вже експлуатують",
    # editorial cover (dossier): kickers, status tags, topics, figure units
    "MALWARE": "ШКІДЛИВЕ ПЗ",
    "BOTNET": "БОТНЕТ",
    "PHISHING": "ФІШИНГ",
    "BREACH": "ЗЛАМ",
    "EXPLOITATION": "ЕКСПЛУАТАЦІЯ",
    "VULNERABILITY": "ВРАЗЛИВІСТЬ",
    "ZERO-DAY": "НУЛЬОВОГО ДНЯ",
    "FRAUD": "ШАХРАЙСТВО",
    "RANSOMWARE": "ПРОГРАМА-ВИМАГАЧ",
    "REPORT": "ЗВІТ",
    "CONFIRMED": "ПІДТВЕРДЖЕНО",
    "COMPROMISE CONFIRMED": "ЗЛАМ ПІДТВЕРДЖЕНО",
    "ATTACKS OBSERVED": "ЗАФІКСОВАНО АТАКИ",
    "SUSPECTED": "ЙМОВІРНО",
    "DRONES": "ДРОНИ",
    "CAMERAS": "КАМЕРИ",
    "WIPER": "ВАЙПЕР",
    "ROOTKITS": "РУТКІТИ",
    "RADAR": "РАДАРИ",
    "CERTIFICATES": "СЕРТИФІКАТИ",
    "LEAK": "ВИТІК",
    "APP": "ЗАСТОСУНОК",
    "AI": "ШІ",
    "WEBSITE": "САЙТ",
    "CYBERATTACK": "КІБЕРАТАКА",
    "CYBERSECURITY": "КІБЕРБЕЗПЕКА",
    "DEEPFAKES": "ДІПФЕЙКИ",
    "HELPDESK": "СЛУЖБА ПІДТРИМКИ",
    "PENTESTING": "ПЕНТЕСТИ",
    "MAP": "МАПА",
    "CONFERENCE": "КОНФЕРЕНЦІЯ",
    "ESPIONAGE": "ШПИГУНСТВО",
    "HACKERS": "ХАКЕРИ",
    "UNDER INVESTIGATION": "РОЗСЛІДУВАННЯ",
    "UNVERIFIED CLAIM": "НЕПІДТВЕРДЖЕНА ЗАЯВА",
    "ANALYSIS": "АНАЛІТИКА",
    "Briefing": "Огляд",
    "Malware": "Шкідливе ПЗ",
    "Botnet": "Ботнет",
    "Phishing": "Фішинг",
    "Breach": "Злам",
    "Exploitation": "Експлуатація",
    "Vulnerability": "Вразливість",
    "Zero-day": "Вразливість нульового дня",
    "Fraud": "Шахрайство",
    "Ransomware": "Програма-вимагач",
    "accounts": "акаунтів",
    "people": "людей",
    "records": "записів",
    "videos": "відео",
    # breach notices
    "EMPLOYEE": "ПРАЦІВНИК",
    "HACK": "ЗЛАМ",
    "ATTACK": "АТАКА",
    "COMPROMISE": "КОМПРОМЕТАЦІЯ",
    "BREACH DENIED": "ЗЛАМ СПРОСТОВАНО",
    "ALLEGED": "НІБИТО",
    "IT PROVIDER": "ІТ-ПОСТАЧАЛЬНИК",
    "SUPPLIER": "ПОСТАЧАЛЬНИК",
    "cloud provider": "хмарний провайдер",
    "customers affected": "постраждалих клієнтів",
    "customers notified": "повідомлених клієнтів",
    "employees affected": "постраждалих працівників",
    "employees notified": "повідомлених працівників",
    "drivers affected": "постраждалих водіїв",
    "drivers notified": "повідомлених водіїв",
    "subscribers affected": "постраждалих підписників",
    "subscribers notified": "повідомлених підписників",
    "customer records": "записів клієнтів",
    "customer accounts": "акаунтів клієнтів",
    "employee records": "записів працівників",
    "employee accounts": "акаунтів працівників",
    "driver records": "записів водіїв",
    "driver accounts": "акаунтів водіїв",
    "subscriber records": "записів підписників",
    "subscriber accounts": "акаунтів підписників",
    "payment card data": "дані платіжних карток",
    "employee data": "дані працівників",
    "driver data": "дані водіїв",
    "email addresses": "адреси електронної пошти",
    "customer data": "дані клієнтів",
    "organizations": "організацій",
    "IT PROVIDER HACK": "ЗЛАМ ІТ-ПОСТАЧАЛЬНИКА",
    "IT PROVIDER BREACH": "ВИТІК В ІТ-ПОСТАЧАЛЬНИКА",
    "IT PROVIDER ATTACK": "АТАКА НА ІТ-ПОСТАЧАЛЬНИКА",
    "IT PROVIDER COMPROMISE": "КОМПРОМЕТАЦІЯ ІТ-ПОСТАЧАЛЬНИКА",
    "SUPPLIER HACK": "ЗЛАМ ПОСТАЧАЛЬНИКА",
    "SUPPLIER BREACH": "ВИТІК У ПОСТАЧАЛЬНИКА",
    "SUPPLIER ATTACK": "АТАКА НА ПОСТАЧАЛЬНИКА",
    "SUPPLIER COMPROMISE": "КОМПРОМЕТАЦІЯ ПОСТАЧАЛЬНИКА",
    "VIA IT PROVIDER": "ЧЕРЕЗ ІТ-ПОСТАЧАЛЬНИКА",
    "VIA SUPPLIER": "ЧЕРЕЗ ПОСТАЧАЛЬНИКА",
    # malware campaigns
    "Malware campaign": "Кампанія шкідливого ПЗ",
    # compromised sites
    "sites": "сайтів",
    # phishing
    "VOICE PHISHING": "ГОЛОСОВИЙ ФІШИНГ",
    "SINGLE SIGN-ON": "СИСТЕМА ЄДИНОГО ВХОДУ",
}

#: Technical terms and abbreviations a label table may contain that keep their
#: established form in Ukrainian (never translated). "SSO" is drawn as "SSO";
#: only the spelled-out label "SINGLE SIGN-ON" becomes "СИСТЕМА ЄДИНОГО ВХОДУ".
KEEP = frozenset({"SSO", "CISA KEV", "KEV", "CVE", "CVSS", "eBPF", "DDoS", "MFA", "VPN", "API", "SMS", "IT", "OT",
                  "Q1", "Q2", "Q3", "Q4", "VM",
                  "ICS", "RCE", "HTTP", "HTTPS", "DNS", "TLS", "SQL", "USB", "AWS", "GPU", "CPU"})

_MORE = re.compile(r"^\+(\d+) more$")
_CYRILLIC = re.compile(r"[Ѐ-ӿ]")


class MissingLabel(KeyError):
    """A renderer label with no Ukrainian form: add it to `UA` (never draw it in English)."""


def tr(label: str, locale: str) -> str:
    """The label as the `locale` edition shows it. English: unchanged."""
    if locale != "ua" or not label:
        return label
    if label in UA:
        return UA[label]
    if label in KEEP:
        return label
    m = _MORE.match(label)
    if m:
        return f"+{m.group(1)} ще"
    raise MissingLabel(label)


_UNIT = {"M": " млн", "K": " тис.", "B": " млрд"}


def figure(value: str, locale: str) -> str:
    """A figure the renderer formatted with an English unit letter ('~37.6M+',
    '$2.5M', '40K'), as the `locale` image writes it ('~37,6 млн+', '$2,5 млн').
    The number itself is the source's; anything else is returned unchanged."""
    if locale != "ua":
        return value
    m = re.fullmatch(r"(~?)([$€£]?)([\d.,]+)([MKB])(\+?)", value)
    if not m:
        return value
    return f"{m.group(1)}{m.group(2)}{m.group(3).replace('.', ',')}{_UNIT[m.group(4)]}{m.group(5)}"


def more(n: int, locale: str) -> str:
    """The "+N more" row."""
    return tr(f"+{n} more", locale)


def is_localized(scene: str) -> bool:
    return scene in LOCALIZED_SCENES


def english_words(labels: Iterable[str], allowed: Iterable[str]) -> list[str]:
    """Drawn labels of a UA image that read as English renderer words: Latin
    letters with no Cyrillic, not one of the story's own names/ids (`allowed`,
    compared case-insensitively) and not a kept technical term. The check that a
    Ukrainian image carries no untranslated renderer label."""
    ok = {a.lower() for a in allowed} | {k.lower() for k in KEEP} | {"cyberalertx"}
    english = {e.lower() for e in UA}
    out = []
    for lab in labels:
        if _CYRILLIC.search(lab) or lab.lower() in ok:
            continue
        words = re.findall(r"[A-Za-z][A-Za-z'-]+", lab)
        if not words:
            continue                                  # numbers, ids, symbols
        if lab.lower() in english or any(w.lower() in english for w in words if len(w) > 3):
            out.append(lab)
    return out


__all__ = ["KEEP", "LOCALIZED_SCENES", "MissingLabel", "UA", "english_words", "figure", "is_localized", "more", "tr"]
