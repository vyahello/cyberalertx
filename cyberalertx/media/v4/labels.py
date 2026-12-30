"""The renderer's own words, in English and Ukrainian.

V4.1 illustrations set some text themselves: headings ("SECURITY ADVISORY"),
status badges ("EXPLOITED"), severity ("CRITICAL"), units ("records"), the
"+N more" row. Everything else an image shows comes from the story and is
never translated: product, company and group names, CVE ids, figures, domains,
code. One story, one set of visual facts, one composition; only these words
change between the EN and the UA image.

`tr(label, locale)` is strict: a scene that asks for a label this table does
not know raises, so a missing translation is a failing test, never English on a
Ukrainian image. Every scene of the catalogue is listed in `LOCALIZED_SCENES`
(tests/test_ua_picture_always.py); a new scene that is not listed yet gives the
Ukrainian edition the localized cover instead (`engine.localize_variant`), so a
story is never left without a picture there.
"""
from __future__ import annotations

import re
from typing import Iterable

#: Scenes whose every renderer-owned word goes through `tr`.
LOCALIZED_SCENES = frozenset({"vuln_advisory", "dossier", "breach_notice", "malware_campaign", "vishing_sso",
                              "credential_phish", "ransomware_impact", "third_party_script", "governance",
                              "mfa_policy", "police_takedown", "ai_offensive_tool", "cloud_breach", "court_case",
                              "credential_exposure", "end_of_support", "weekly_recap", "hpc_hall",
                              "dev_supply_chain", "ai_assisted_attack", "ai_attack_outage",
                              # O95 (6 Dec 2026): these draw no renderer words (only names from the
                              # story), so both editions share one file. Unlisted, their UA editions
                              # had no image and their Telegram/Threads UA posts waited for one.
                              "compromised_sites", "ai_code_audit", "telecom",
                              # O113 (30 Dec 2026): the rest of the catalogue. A scene missing here left the
                              # Ukrainian edition without a picture (the top story of /ua, 30 Dec).
                              "ci_pinning", "code_signing", "crypto_theft", "deepfake_call",
                              "disclosure_deadline", "edge_wiper", "espionage_backdoor", "gpu_cryptominer",
                              "hpc_drawn", "ics_controller", "irc_injection", "kernel_dos", "patch_to_exploit",
                              "payment_skimmer", "refrigeration_controller", "rmm_console", "selfhosted_saas",
                              "session_theft", "usb_worm"})

#: English label -> Ukrainian. Uppercase labels stay uppercase (compact badges);
#: sentence-case labels stay sentence case.
UA: dict[str, str] = {
    # ci_pinning
    "official": "оригінал",
    "look-alike": "підробка",
    "a tag can be moved": "тег можна перемістити",
    "a SHA pins one": "SHA закріплює",
    "exact version": "точну версію",
    "pinned SHA": "закріплений SHA",
    "official history": "офіційна історія",
    "same fingerprint": "той самий відбиток",
    # code_signing, crypto_theft, deepfake_call
    "code signing": "підпис коду",
    "build": "збірка",
    "STOLEN": "ВИКРАДЕНО",
    "crypto": "крипто",
    "stolen": "викрадено",
    "in crypto stolen": "викрадено у криптовалюті",
    # edge_wiper, irc_injection
    "root access": "доступ root",
    "IRC server": "IRC-сервер",
    "delimiter not neutralised": "роздільник не знешкоджено",
    "command": "команда",
    # payment_skimmer
    "Card number": "Номер картки",
    "Expiry": "Термін дії",
    "Pay": "Сплатити",
    "Checkout": "Оплата",
    # ics_controller without a product name
    "INDUSTRIAL SYSTEMS": "ПРОМИСЛОВІ СИСТЕМИ",
    # selfhosted_saas, usb_worm
    "SELF-HOSTED": "ВЛАСНИЙ СЕРВЕР",
    "USB worm": "USB-хробак",
    "spreads": "поширює",
    "back": "знову через",                              # "знову через 5 років після ліквідації"
    "after takedown": "після ліквідації",
    # session_theft
    "session token": "токен сесії",
    "replay": "повтор",
    "phishing kit": "фішинговий набір",
    "phishing relay": "фішинговий ретранслятор",
    "live proxy": "проксі-сервер",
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
    "exposed data": "розкриті дані",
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
    "Router": "Роутер", "Firewall": "Фаєрвол", "Server": "Сервер", "Browser": "Браузер", "Fridge": "Холодильник", "Robots": "Роботи", "Websites": "Сайти",
    "Update": "Оновлення", "Password": "Пароль", "OS": "ОС",
    "EXPLOITED FLAG": "ВЖЕ АТАКУЮТЬ", "TAKEOVER": "ЗАХОПЛЕННЯ", "HACKED": "ЗЛАМАНО",
    "TROJANIZED": "ТРОЯНІЗОВАНО",                # a status: modified to carry a Trojan (never generic "infected")
    "TROJANIZED ADJ": "ТРОЯНІЗОВАНИЙ",           # the same, before a noun
    "BLANK": "ПОРОЖНІЙ", "DEFAULT": "ЗА ЗАМОВЧУВАННЯМ", "OPEN": "ВІДКРИТО", "FLAW": "ВРАЗЛИВІСТЬ",
    # hpc_hall (and the drawn hall it falls back to)
    "OFFLINE": "ВИМКНЕНО",
    "after a security breach": "після зламу",
    # credential_exposure
    "LOGINS AND PASSWORDS": "ЛОГІНІВ І ПАРОЛІВ",
    "AMONG THEM": "СЕРЕД НИХ",
    "DOCUMENTS": "ДОКУМЕНТІВ",
    "OPEN ACCESS": "ВІДКРИТИЙ ДОСТУП",
    "NO PASSWORD": "БЕЗ ПАРОЛЯ",
    "NO ENCRYPTION": "БЕЗ ШИФРУВАННЯ",
    "NEARLY": "МАЙЖЕ", "ABOUT": "БЛИЗЬКО", "OVER": "ПОНАД",
    "BILLION": "МЛРД", "MILLION": "МЛН", "THOUSAND": "ТИС.",
    # ai_assisted_attack
    "SUSPECTED AI-ASSISTED ATTACK": "ЙМОВІРНА АТАКА З ВИКОРИСТАННЯМ ШІ",
    # ai_attack_outage
    "AI-POWERED ATTACK": "АТАКА З ВИКОРИСТАННЯМ ШІ",
    "SYSTEMS OFFLINE": "СИСТЕМИ ВИМКНЕНО",
    "WEBSITE OFFLINE": "САЙТ НЕ ПРАЦЮЄ",
    "CLOUD SERVICES SUSPENDED": "ХМАРНІ СЕРВІСИ ЗУПИНЕНО",
    # ai_offensive_tool
    "AI TOOL": "ШІ-ІНСТРУМЕНТ",
    "PENTEST": "ПЕНТЕСТ",
    "WARNING": "ПОПЕРЕДЖЕННЯ",
    "AI PENTEST TOOL": "ШІ-ІНСТРУМЕНТ ДЛЯ ПЕНТЕСТІВ",
    "AI pentest tool": "ШІ-інструмент для пентестів",
    "linked to a": "пов'язаний зі",
    "cloud breach": "зламом хмари",
    "can be hacked back": "можуть зламати",
    "by its targets": "його ж цілі",
    "used to search": "шукав дані",
    "hacked servers": "на зламаних серверах",
    "used in": "використали",
    "real attacks": "у реальних атаках",
    "used to break into": "використовують для зламу",
    "corporate networks": "корпоративних мереж",
    # police_takedown: the action on the tape, the group, the authorities, the tags
    "SEIZED": "ВИЛУЧЕНО",
    "TAKEN DOWN": "ЛІКВІДОВАНО",
    "ARRESTED": "ЗАТРИМАНО",                              # police took suspects into custody
    "ARRESTED FORMAL": "ЗААРЕШТОВАНО",                    # only a formal (court-ordered) arrest: see arrest_key()
    "CHARGED": "ОБВИНУВАЧЕНО",
    "SUSPICION NOTIFIED": "ПІДОЗРА",                     # a Ukrainian notice of suspicion, not an indictment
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
    "FBI": "ФБР", "Europol": "Європол", "Interpol": "Інтерпол",
    "US DOJ": "Мін'юст США",                      # compact; the full name where the layout allows it
    "US DOJ FULL": "Міністерство юстиції США",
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
    "GUILTY PLEA": "ВИЗНАННЯ ВИНИ",
    "SENTENCED": "ЗАСУДЖЕНО",
    "CONVICTED": "ОБВИНУВАЛЬНИЙ ВИРОК",
    "LAWSUIT": "ПОЗОВ",
    "IN COURT": "У СУДІ",
    "COURT DECISION": "РІШЕННЯ СУДУ",
    "crypto heist charges": "обвинувачення в крадіжці криптовалюти",
    "crypto theft charges": "обвинувачення в крадіжці криптовалюти",
    "CHARGES": "ОБВИНУВАЧЕННЯ",
    "LEAKED": "ЗЛИТО",
    "PRISON SENTENCE": "СТРОК УВ'ЯЗНЕННЯ",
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
    "flaws patched": ("вразливість виправлено", "вразливості виправлено", "вразливостей виправлено",
                      "вразливості виправлено"),
    "flaws disclosed": ("вразливість розкрито", "вразливості розкрито", "вразливостей розкрито",
                        "вразливості розкрито"),
    "days": ("день", "дні", "днів", "дня"),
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
    "retailers": ("ритейлер", "ритейлери", "ритейлерів", "ритейлера"),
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

#: Grammatical gender of the counted organisation nouns (f, m, n; "p" plural-only),
#: for a qualifier the sources put before them ("40 Irish credit unions").
GENDER: dict[str, str] = {
    "organizations": "f", "organisations": "f", "credit unions": "f", "banks": "m", "hospitals": "f",
    "companies": "f", "firms": "f", "businesses": "f", "schools": "f", "universities": "m", "councils": "f",
    "municipalities": "f", "agencies": "n", "retailers": "m", "insurers": "m", "clinics": "f", "pharmacies": "f",
    "school districts": "m",
}
#: Qualifiers the sources put before a counted noun, as Ukrainian adjective stems
#: (hard declension: ірландськ-ий/-а/-е/-і/-их/-ого/-ої). A qualifier not listed
#: raises MissingLabel: it is never dropped and never drawn in English.
QUALIFIERS: dict[str, str] = {
    "irish": "ірландськ", "british": "британськ", "english": "англійськ", "scottish": "шотландськ",
    "welsh": "валлійськ", "us": "американськ", "u.s.": "американськ", "american": "американськ",
    "canadian": "канадськ", "australian": "австралійськ", "ukrainian": "українськ", "german": "німецьк",
    "french": "французьк", "dutch": "нідерландськ", "polish": "польськ", "spanish": "іспанськ",
    "italian": "італійськ", "swiss": "швейцарськ", "swedish": "шведськ", "danish": "данськ",
    "norwegian": "норвезьк", "finnish": "фінськ", "belgian": "бельгійськ", "austrian": "австрійськ",
    "czech": "чеськ", "romanian": "румунськ", "moldovan": "молдовськ", "japanese": "японськ",
    "korean": "корейськ", "indian": "індійськ", "brazilian": "бразильськ", "mexican": "мексиканськ",
    "israeli": "ізраїльськ", "european": "європейськ", "regional": "регіональн", "local": "місцев",
    "rural": "сільськ", "public": "державн", "private": "приватн", "federal": "федеральн",
    "municipal": "муніципальн", "national": "національн", "small": "невелик", "major": "велик",
    "large": "велик",
}
#: Hard-declension adjective endings by the number's form and the noun's gender.
_ADJ_END: dict[str, dict[str, str]] = {
    "one": {"m": "ий", "f": "а", "n": "е", "p": "і"}, "few": dict.fromkeys("mfnp", "і"),
    "many": dict.fromkeys("mfnp", "их"), "frac": {"m": "ого", "f": "ої", "n": "ого", "p": "их"}}


def qualified(qualifier: str, noun: str, value: str, locale: str) -> str:
    """A counted noun with the qualifier the sources give it, in the form the
    number takes: "40 Irish credit unions" -> "ірландських кредитних спілок",
    "1 Irish credit union" -> "ірландська кредитна спілка". English unchanged.
    A qualifier this table does not know raises (never dropped)."""
    if locale != "ua":
        return f"{qualifier} {noun}".strip()
    base = count(noun, value, locale)
    if not qualifier.strip():
        return base
    form = ("one", "few", "many", "frac")[plural(value)]
    gender = GENDER.get(noun, "f")
    words = []
    for w in qualifier.split():
        stem = QUALIFIERS.get(w.lower())
        if stem is None:
            raise MissingLabel(f"qualifier {w!r}")
        words.append(stem + _ADJ_END[form][gender])
    return " ".join(words + [base])


#: Agencies the sources name, drawn by their Ukrainian names on a UA image wherever
#: a story name is shown (FBI -> ФБР). Companies, products and groups never are.
AGENCIES = frozenset({"FBI", "Europol", "Interpol"})


#: A descriptive AI modifier the sources put before a name ("AI-powered React2Keys"):
#: the name stays, the description is Ukrainian and follows it.
_AI_MODIFIER = re.compile(r"^AI[- ](powered|driven|based|enabled|assisted)\s+(\S.*)$", re.I)
_AI_MODIFIER_UA = {"assisted": "з використанням ШІ"}


def name(s: str, locale: str) -> str:
    """A story name as the `locale` image draws it: unchanged, except an agency
    (ФБР) and a descriptive AI modifier ("React2Keys на основі ШІ")."""
    if locale == "ua":
        m = _AI_MODIFIER.match(s)
        if m:
            return f"{name(m.group(2), locale)} {_AI_MODIFIER_UA.get(m.group(1).lower(), 'на основі ШІ')}"
    return tr(s, locale) if s in AGENCIES else s


#: A formal arrest (a court's custody order, remand), as opposed to police
#: detaining suspects: "arrested" alone in a report is ЗАТРИМАНО.
_FORMAL_ARREST = re.compile(r"заарештува\w*|взят\w* під варт|під варту|запобіжн\w* зах\w*|remanded|"
                            r"formally arrested|court[- ]ordered (?:arrest|detention)|ordered (?:\w+ ){0,3}"
                            r"(?:arrest|detention|held in custody)", re.I)


def arrest_key(text: str) -> str:
    """The dictionary key for an "ARRESTED" the sources state: ЗААРЕШТОВАНО only
    for a formal arrest they describe, else ЗАТРИМАНО (taken into custody)."""
    return "ARRESTED FORMAL" if _FORMAL_ARREST.search(text or "") else "ARRESTED"

#: Technical terms and abbreviations a label table may contain that keep their
#: established form in Ukrainian (never translated). "SSO" is drawn as "SSO";
#: only the spelled-out label "SINGLE SIGN-ON" becomes "СИСТЕМА ЄДИНОГО ВХОДУ".
KEEP = frozenset({"SSO", "CISA KEV", "KEV", "CVE", "CVSS", "eBPF", "DDoS", "MFA", "VPN", "API", "SMS", "IT", "OT",
                  "Q1", "Q2", "Q3", "Q4", "VM", "2FA", "RMM", "SSH", "0-DAY", "admin:admin",
                  "ICS", "RCE", "HTTP", "HTTPS", "DNS", "TLS", "SQL", "USB", "AWS", "GPU", "CPU",
                  "CVC", "SaaS", "SET"})             # SET: a key printed on the device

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


def bare(noun: str, locale: str) -> str:
    """A counted noun drawn with no figure before it (a heading in its own right):
    English unchanged; Ukrainian in the nominative plural ("акаунти"), never the
    genitive a number would take ("акаунтів")."""
    if locale != "ua":
        return noun
    if noun in FORMS:
        return FORMS[noun][1]
    return tr(noun, locale)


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
        return f"і ще {m.group(1)}"
    raise MissingLabel(label)


_UNIT = {"M": " млн", "K": " тис.", "B": " млрд"}


def figure(value: str, locale: str) -> str:
    """A figure as the renderer formats it ('~37.6M+', '$2.5M', '40,000', '4,000+'),
    as the `locale` image writes it ('~37,6 млн+', '$2,5 млн', '40 000', '4 000+',
    grouped with non-breaking spaces). The number itself is the source's; CVE ids,
    versions and anything that is not a figure are returned unchanged."""
    if locale != "ua":
        return value
    num = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"    # a figure, never a version ("1.31.9") or an id
    m = re.fullmatch(r"(~?)([$€£]?)" + num + r"([MKB])(\+?)", value)
    if m:
        if m.group(2) == "$":
            # Ukrainian puts the currency after the amount: "$40.5M" -> "40,5 млн дол."
            return f"{m.group(1)}{_digits(m.group(3))}{NBSP}{_UNIT[m.group(4)].strip()}{m.group(5)}{NBSP}дол."
        return f"{m.group(1)}{m.group(2)}{_digits(m.group(3))}{_UNIT[m.group(4)]}{m.group(5)}"
    m = re.fullmatch(r"(~?)([$€£]?)" + num + r"(\+?)", value)
    if not m:
        return value
    if m.group(2) == "$":
        return f"{m.group(1)}{_digits(m.group(3))}{m.group(4)}{NBSP}дол."
    return f"{m.group(1)}{m.group(2)}{_digits(m.group(3))}{m.group(4)}"


NBSP = "\u00a0"


def _digits(n: str) -> str:
    """A figure's digits as Ukrainian writes them; the value is unchanged. The
    renderer formats figures with "," between thousands and "." before decimals:
    "40,000" -> "40 000" (non-breaking space), "37.6" -> "37,6"."""
    whole, _, frac = n.partition(".")
    whole = whole.replace(",", NBSP)
    return whole + ("," + frac if frac else "")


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


__all__ = ["AGENCIES", "FORMS", "GENDER", "KEEP", "LOCALIZED_SCENES", "MissingLabel", "NBSP", "QUALIFIERS", "UA",
           "arrest_key", "bare", "count", "english_words", "figure", "fixed_in", "is_localized", "more", "name",
           "plural", "qualified", "tr"]
