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
                              "credential_phish", "ransomware_impact", "third_party_script", "governance",
                              "mfa_policy", "police_takedown", "ai_offensive_tool", "cloud_breach", "court_case",
                              "credential_exposure", "end_of_support", "weekly_recap", "hpc_hall",
                              "dev_supply_chain"})

#: English label -> Ukrainian. Uppercase labels stay uppercase (compact badges);
#: sentence-case labels stay sentence case.
UA: dict[str, str] = {
    # vulnerability advisories and status badges (same words as the UA site's evidence states)
    "SECURITY ADVISORY": "ПОПЕРЕДЖЕННЯ ПРО БЕЗПЕКУ",
    "ADVISORY": "ПОПЕРЕДЖЕННЯ",
    "Advisory": "Попередження",
    "EXPLOITED": "ЕКСПЛУАТАЦІЮ ПІДТВЕРДЖЕНО",
    "SUSPECTED EXPLOITATION": "ЙМОВІРНА ЕКСПЛУАТАЦІЯ",
    "PROOF OF CONCEPT": "ДЕМОНСТРАЦІЯ КОНЦЕПЦІЇ",       # a researcher's demonstration
    "PROOF-OF-CONCEPT EXPLOIT": "Є PoC-ЕКСПЛОЙТ",          # only when the sources name exploit code
    "PATCH AVAILABLE": "Є ВИПРАВЛЕННЯ",
    "PATCHING URGED": "РЕКОМЕНДУЮТЬ ВСТАНОВИТИ ОНОВЛЕННЯ",
    "DISCLOSED": "ОПРИЛЮДНЕНО",
    "CRITICAL": "КРИТИЧНИЙ",
    "HIGH": "ВИСОКИЙ",
    "MEDIUM": "СЕРЕДНІЙ",
    "LOW": "НИЗЬКИЙ",
    "FIXED IN": "ВИПРАВЛЕНО В",                         # "У" before в/ф: see fixed_in()
    "FIXED IN/U": "ВИПРАВЛЕНО У",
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
    "ZERO-DAY": "ВРАЗЛИВІСТЬ НУЛЬОВОГО ДНЯ",
    "FRAUD": "ШАХРАЙСТВО",
    "RANSOMWARE": "ПРОГРАМА-ВИМАГАЧ",
    "REPORT": "ЗВІТ",
    "CONFIRMED": "ПІДТВЕРДЖЕНО",
    "COMPROMISE CONFIRMED": "КОМПРОМЕТАЦІЮ ПІДТВЕРДЖЕНО",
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
    "UNDER INVESTIGATION": "ТРИВАЄ РОЗСЛІДУВАННЯ",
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
    "ALLEGED": "ЗАЯВА ПРО ЗЛАМ",                         # an attributed claim, not a fact
    "ALLEGED LEAK": "ЗАЯВА ПРО ВИТІК",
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
    # mfa_policy
    "password": "пароль",
    "no second factor": "без другого фактора",
    "blank password": "порожній пароль",
    "default": "за замовчуванням",
    # end_of_support
    "END OF SUPPORT": "ПІДТРИМКУ ПРИПИНЕНО",
    "End of support": "Підтримку припинено",
    "no security patches": "без оновлень безпеки",
    "retire and replace": "списати й замінити",
    "firewall": "брандмауер", "firewalls": "брандмауери", "router": "маршрутизатор", "routers": "маршрутизатори",
    "switch": "комутатор", "switches": "комутатори", "appliance": "пристрій", "appliances": "пристрої",
    "gateway": "шлюз", "gateways": "шлюзи", "server": "сервер", "servers": "сервери", "device": "пристрій",
    "devices": "пристрої", "access point": "точка доступу", "access points": "точки доступу",
    "controller": "контролер", "controllers": "контролери",
    # weekly_recap tiles and flags
    "Server": "Сервер", "Browser": "Браузер", "Fridge": "Холодильник", "Robots": "Роботи", "Websites": "Сайти",
    "Update": "Оновлення", "Password": "Пароль",
    "EXPLOITED FLAG": "ЕКСПЛУАТУЄТЬСЯ", "TAKEOVER": "ЗАХОПЛЕННЯ", "HACKED": "ЗЛАМАНО", "TROJANIZED": "ЗАРАЖЕНО",
    "BLANK": "ПОРОЖНІЙ", "DEFAULT": "ЗА ЗАМОВЧУВАННЯМ", "OPEN": "ВІДКРИТО", "FLAW": "ВРАЗЛИВІСТЬ",
    # hpc_hall (and the drawn hall it falls back to)
    "OFFLINE": "ВИМКНЕНО",
    "after a security breach": "після порушення безпеки",
    # credential_exposure
    "LOGINS AND PASSWORDS": "ЛОГІНІВ І ПАРОЛІВ",
    "AMONG THEM": "СЕРЕД НИХ",
    "DOCUMENTS": "ДОКУМЕНТІВ",
    "OPEN ACCESS": "ВІДКРИТИЙ ДОСТУП",
    "NO PASSWORD": "БЕЗ ПАРОЛЯ",
    "NO ENCRYPTION": "БЕЗ ШИФРУВАННЯ",
    "NEARLY": "МАЙЖЕ", "ABOUT": "БЛИЗЬКО", "OVER": "ПОНАД",
    "BILLION": "МЛРД", "MILLION": "МЛН", "THOUSAND": "ТИС.",
    # ai_offensive_tool
    "AI TOOL": "ШІ-ІНСТРУМЕНТ",
    "PENTEST": "ПЕНТЕСТ",
    "WARNING": "ПОПЕРЕДЖЕННЯ",
    "CLOUD BREACH": "ЗЛАМ ХМАРИ",
    "AI PENTEST TOOL": "ШІ-ІНСТРУМЕНТ ДЛЯ ПЕНТЕСТІВ",
    "AI pentest tool": "ШІ-інструмент для пентестів",
    "linked to the": "пов'язаний зі",
    "cloud breach": "зламом хмари",
    "used to break into": "використовують для зламу",
    "corporate networks": "корпоративних мереж",
    # police_takedown: the action on the tape, the group, the authorities, the tags
    "SEIZED": "ВИЛУЧЕНО",
    "TAKEN DOWN": "ЛІКВІДОВАНО",
    "ARRESTED": "ЗАТРИМАНО",
    "CHARGED": "ОБВИНУВАЧЕНО",
    "EXPOSED": "ВИКРИТО",
    "RANSOMWARE GANG": "УГРУПОВАННЯ ВИМАГАЧІВ",
    "RANSOMWARE SUSPECTS": "ПІДОЗРЮВАНІ У ВИМАГАННІ",
    "FRAUD RING": "ШАХРАЙСЬКЕ УГРУПОВАННЯ",
    "BOTNET OPERATORS": "ОПЕРАТОРИ БОТНЕТУ",
    "PHISHING GANG": "ФІШИНГОВЕ УГРУПОВАННЯ",
    "CRIMINAL GROUP": "ЗЛОЧИННЕ УГРУПОВАННЯ",
    "SUSPECTS": "ПІДОЗРЮВАНІ",
    "National Police": "Нацполіція", "Cyber Police": "Кіберполіція", "SBU": "СБУ", "Prosecutors": "Прокуратура",
    "Police": "Поліція",
    "Ukrainian authorities": "Українська влада", "Ukrainian police": "Українська поліція",
    "Ukrainian law enforcement": "Українські правоохоронці", "Ukrainian prosecutors": "Українська прокуратура",
    "Ukraine": "Україна", "US": "США", "USA": "США", "UK": "Велика Британія", "Britain": "Велика Британія",
    "Germany": "Німеччина", "France": "Франція", "Netherlands": "Нідерланди", "Poland": "Польща",
    "Spain": "Іспанія", "Italy": "Італія", "Brazil": "Бразилія", "India": "Індія", "China": "Китай",
    "Russia": "Росія", "Iran": "Іран", "Japan": "Японія", "Korea": "Корея", "Canada": "Канада",
    "Australia": "Австралія", "Romania": "Румунія", "Moldova": "Молдова", "Georgia": "Грузія", "Europe": "Європа",
    "EU": "ЄС",
    "in ransoms": "викупу",
    "reported losses": "заявлених збитків",
    "reported": "за повідомленнями",
    "AI calling platform": "ШІ-платформа для дзвінків",
    "incoming call": "вхідний дзвінок",
    "IT SUPPORT": "ІТ-ПІДТРИМКА",
    "servers and domains": "сервери й домени",
    # dev_supply_chain
    "ISSUED TO": "ВИДАНО",
    "MARKETPLACE": "МАРКЕТПЛЕЙС",
    "Extension": "Розширення",
    "extension": "розширення",
    "MALICIOUS VERSION": "ШКІДЛИВА ВЕРСІЯ",
    "REPORTED": "Є ПОВІДОМЛЕННЯ",
    "contents not described in the reports": "вміст у повідомленнях не описано",
    # court_case
    "ACQUITTED": "ВИПРАВДАНО",
    "CLEARED": "ЗНЯТО ОБВИНУВАЧЕННЯ",
    "EXTRADITED": "ЕКСТРАДОВАНО",
    "GUILTY PLEA": "ВИЗНАННЯ ПРОВИНИ",
    "SENTENCED": "ЗАСУДЖЕНО",
    "CONVICTED": "ОБВИНУВАЛЬНИЙ ВИРОК",
    "LAWSUIT": "ПОЗОВ",
    "IN COURT": "У СУДІ",
    "COURT DECISION": "РІШЕННЯ СУДУ",
    "crypto heist charges": "обвинувачення в крадіжці криптовалюти",
    "crypto theft charges": "обвинувачення в крадіжці криптовалюти",
    "CHARGES": "ОБВИНУВАЧЕННЯ",
    "LEAKED": "ЗЛИТО",
    "PRISON SENTENCE": "ТЕРМІН УВ'ЯЗНЕННЯ",
    "FACES UP TO": "ЗАГРОЖУЄ ДО",
    "sentenced to": "засуджено до",
    "faces up to": "загрожує до",
}

#: Nouns drawn after a number, in the four Ukrainian forms the number decides:
#: (1, 21, 31 ...; 2-4, 22-24 ...; 0, 5-20, 25-30 ... and after "млн"; a
#: fraction "2,5"). `count()` picks one.
FORMS: dict[str, tuple[str, str, str, str]] = {
    "flaws": ("вразливість", "вразливості", "вразливостей", "вразливості"),
    "flaws fixed": ("вразливість виправлено", "вразливості виправлено", "вразливостей виправлено",
                    "вразливості виправлено"),
    "accounts": ("акаунт", "акаунти", "акаунтів", "акаунта"),
    "people": ("людина", "людини", "людей", "людини"),
    "records": ("запис", "записи", "записів", "запису"),
    "videos": ("відео", "відео", "відео", "відео"),
    "sites": ("сайт", "сайти", "сайтів", "сайту"),
    "years": ("рік", "роки", "років", "року"),
    "years after up to": ("року", "років", "років", "року"),          # "до 21 року", "до 2 років"
    "logins": ("логін", "логіни", "логінів", "логіна"),
    "stolen logins": ("викрадений логін", "викрадені логіни", "викрадених логінів", "викраденого логіна"),
    "credentials": ("обліковий запис", "облікові записи", "облікових записів", "облікового запису"),
    "stolen credentials": ("викрадений обліковий запис", "викрадені облікові записи", "викрадених облікових записів",
                           "викраденого облікового запису"),
    "passwords": ("пароль", "паролі", "паролів", "пароля"),
    "stolen passwords": ("викрадений пароль", "викрадені паролі", "викрадених паролів", "викраденого пароля"),
    "stolen accounts": ("викрадений акаунт", "викрадені акаунти", "викрадених акаунтів", "викраденого акаунта"),
    "domains": ("домен", "домени", "доменів", "домену"),
    "servers": ("сервер", "сервери", "серверів", "сервера"),
    # affected organisations (brief._ORG_NOUNS); a qualifier before the noun ("Irish") is not drawn
    "organizations": ("організація", "організації", "організацій", "організації"),
    "organisations": ("організація", "організації", "організацій", "організації"),
    "credit unions": ("кредитна спілка", "кредитні спілки", "кредитних спілок", "кредитної спілки"),
    "banks": ("банк", "банки", "банків", "банку"),
    "hospitals": ("лікарня", "лікарні", "лікарень", "лікарні"),
    "companies": ("компанія", "компанії", "компаній", "компанії"),
    "firms": ("компанія", "компанії", "компаній", "компанії"),
    "businesses": ("компанія", "компанії", "компаній", "компанії"),
    "schools": ("школа", "школи", "шкіл", "школи"),
    "universities": ("університет", "університети", "університетів", "університету"),
    "councils": ("рада", "ради", "рад", "ради"),
    "municipalities": ("громада", "громади", "громад", "громади"),
    "agencies": ("агентство", "агентства", "агентств", "агентства"),
    "retailers": ("рітейлер", "рітейлери", "рітейлерів", "рітейлера"),
    "insurers": ("страховик", "страховики", "страховиків", "страховика"),
    "clinics": ("клініка", "клініки", "клінік", "клініки"),
    "pharmacies": ("аптека", "аптеки", "аптек", "аптеки"),
    "school districts": ("шкільний округ", "шкільні округи", "шкільних округів", "шкільного округу"),
}
# affected people, by who they are and what happened to them (breach_notice)
for _who, (_one, _few, _many, _gs) in {
        "customers": ("клієнт", "клієнти", "клієнтів", "клієнта"),
        "employees": ("працівник", "працівники", "працівників", "працівника"),
        "drivers": ("водій", "водії", "водіїв", "водія"),
        "subscribers": ("підписник", "підписники", "підписників", "підписника")}.items():
    FORMS[f"{_who} affected"] = (f"постраждалий {_one}", f"постраждалі {_few}", f"постраждалих {_many}",
                                 f"постраждалого {_gs}")
    FORMS[f"{_who} notified"] = (f"повідомлений {_one}", f"повідомлені {_few}", f"повідомлених {_many}",
                                 f"повідомленого {_gs}")
    for _what, _w in (("records", FORMS["records"]), ("accounts", FORMS["accounts"])):
        FORMS[f"{_who[:-1]} {_what}"] = tuple(f"{w} {_many}" for w in _w)  # type: ignore[assignment]
for _k, _v in FORMS.items():
    UA.setdefault(_k, _v[2])          # the form a bare label (no number) takes

#: Technical terms and abbreviations a label table may contain that keep their
#: established form in Ukrainian (never translated). "SSO" is drawn as "SSO";
#: only the spelled-out label "SINGLE SIGN-ON" becomes "СИСТЕМА ЄДИНОГО ВХОДУ".
KEEP = frozenset({"SSO", "CISA KEV", "KEV", "CVE", "CVSS", "eBPF", "DDoS", "MFA", "VPN", "API", "SMS", "IT", "OT",
                  "Q1", "Q2", "Q3", "Q4", "VM", "2FA", "OS", "RMM", "SSH", "0-DAY", "admin:admin",
                  # agencies as the sources name them (see the terminology review: ФБР, Європол)
                  "FBI", "Europol", "Interpol", "US DOJ",
                  "ICS", "RCE", "HTTP", "HTTPS", "DNS", "TLS", "SQL", "USB", "AWS", "GPU", "CPU"})

_MORE = re.compile(r"^\+(\d+) more$")
_SCALED = re.compile(r"[MKB]\+?$|млн|млрд|тис|million|billion|thousand", re.I)


def plural(value: str) -> int:
    """Which of the four `FORMS` a number takes in Ukrainian: 0 (1, 21, 101 ...),
    1 (2-4, 22-24 ...), 2 (0, 5-20, 25-30, 11-14 ..., and any figure with a
    scale word: "2 млн записів"), 3 (a fraction: "2,5 вразливості").
    `value` is the figure as drawn ("~150,000", "4,000+", "37.6M", "3")."""
    v = str(value).strip()
    if _SCALED.search(v):
        return 2
    digits = re.sub(r"^[~≈$€£]+|\+$", "", v)
    digits = re.sub(r"(?<=\d)[ ,.\u00a0](?=\d{3}(?!\d))", "", digits)      # thousands separators
    if re.fullmatch(r"\d+[.,]\d+", digits):
        return 3
    m = re.search(r"\d+", digits)
    if not m:
        return 2
    n = int(m.group(0))
    if n % 10 == 1 and n % 100 != 11:
        return 0
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return 1
    return 2


def count(noun: str, value: str, locale: str) -> str:
    """`noun` as it follows the figure `value` in the `locale` image: English
    unchanged; Ukrainian in the form the number takes ("1 вразливість",
    "3 вразливості", "5 вразливостей", "2 млн записів")."""
    if locale != "ua":
        return noun
    if noun not in FORMS:
        return tr(noun, locale)
    return FORMS[noun][plural(value)]


def fixed_in(next_text: str, locale: str) -> str:
    """The "FIXED IN" heading before the version it introduces: Ukrainian
    "ВИПРАВЛЕНО В" (after a vowel), "ВИПРАВЛЕНО У" when the next word starts
    with в/ф (or is read so: "v2", "8.1" = "вісім")."""
    if locale != "ua":
        return "FIXED IN"
    first = next_text.strip()[:1].lower()
    return tr("FIXED IN/U" if first in ("в", "ф", "v", "f", "w", "8") else "FIXED IN", locale)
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


__all__ = ["FORMS", "KEEP", "LOCALIZED_SCENES", "MissingLabel", "UA", "count", "english_words", "figure", "fixed_in",
           "is_localized", "more", "plural", "tr"]
