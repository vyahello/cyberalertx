# Per-edition illustrations (EN / UA)

26 Nov 2026. Code: `cyberalertx/media/v4/labels.py`, `media/v4/brief.py`
(`EditorialBrief.locale`), `media/v4/kit.py` (`Doc.t`), the localized scenes,
`media/assets.py` (`illustration_for_member`, `edition_illustration`),
`media/engine.py` (`localize_variant`, `localize_existing`), `api/app.py`
(`media.illustrations`), `frontend/lib/illustration.ts`. Tests:
`tests/test_localized_illustrations.py`, `frontend/tests/e2e/edition-images.spec.ts`.

## Why

One illustration served both editions. The V4.1 renderer sets some words of
its own (headings, status badges, severity, units, "+N more"), in English, so
the Ukrainian Drupal article showed "Advisory", "EXPLOITED", "CRITICAL",
"+1 more".

## What sets text in an image (findings)

| Renderer | Generation model | Text in the image |
|---|---|---|
| V2 / V3 programmatic SVG (`media/svg_art.py`) | `cax-svg-1/2/3` | none: language-neutral, shared by both editions |
| V4.1 editorial SVG (`media/v4`) | `cax-editorial-4` | yes: story text (names, CVE ids, figures, domains) and the renderer's own labels |
| V4.1 library photographs | `cax-editorial-4` | a photograph plus a V4.1 annotation (same rules) |
| AI raster (ComfyUI) | none in production | no provider configured (O13/O41) |
| Branded cards (`media/cards`) | `satori/resvg` | already per edition (`card:<id>:<locale>`, UA title) |

V4.1 draws text as vector paths from `media/v4/glyphs.json` (no font lookup at
rasterization), so there is no raster text to edit and no OCR: localizing means
drawing the renderer's labels in Ukrainian. The glyph table had no Cyrillic;
`ops/media/build_glyphs.py --add-cyrillic` added it to all five fonts without
changing any existing glyph (Fira Sans Condensed outlines where Space Grotesk
and Geist Mono have none, scaled to the font's cap height).

## Design: one story, one brief, two words

```
story -> one brief (facts, scene, palette, seed) -> one composition
      -> EN words  -> illus:<story>      (locale "en"; legacy records "")
      -> UA words  -> illus:<story>:ua   (locale "ua")
```

- `EditorialBrief.locale` ("en" | "ua"); the English brief's inputs hash leaves
  it out, so every existing image keeps its hash (nothing is redrawn) and the
  English SVG is byte-identical (verified on all 182 stories of the 26 Nov
  data). The UA brief's hash includes it: its own cache key.
- `Doc.t(label)` gives a renderer label in the image's language from
  `labels.UA`; `tr` raises for an unknown label (a missing translation fails a
  test, it is never drawn in English). Story text never goes through it:
  product, company, group and malware names, CVE ids, numbers and the
  source's own nouns are drawn as they are. Figure units become Ukrainian
  (`~37.6M+` -> `~37,6 млн+`), the number stays the source's.
- Localized scenes (`LOCALIZED_SCENES`): `vuln_advisory`, `dossier`,
  `breach_notice`, `malware_campaign`, `vishing_sso`, `credential_phish`,
  `ransomware_impact`, `third_party_script`, `governance`, and (final pass)
  `mfa_policy`, `police_takedown`, `ai_offensive_tool`, `cloud_breach`,
  `court_case`, `credential_exposure`, `end_of_support`, `weekly_recap`,
  `hpc_hall`, `dev_supply_chain`: every scene a live story uses. Longer Ukrainian strings fit by
  the scenes' existing fit rules, plus: status badges are measured on the
  shown word, right-aligned where the English layout assumed a width, and
  shrunk to the space the layout gives them; a malware tag that would leave
  the frame moves to the row above; a stamp or a barrier-tape word is set to
  the English word's width (the tape repeats it as often, at the same places).
- Files are content-addressed: a scene that draws no renderer words renders
  identical bytes for both editions and the two records share one file.

## Terminology

The approved renderer terms (26 Nov 2026 review) are in `labels.UA`; changing one
changes only the UA images that draw it (EN images are pinned byte-identical
by `test_the_english_svg_is_byte_identical`).

| English label | Ukrainian |
|---|---|
| ADVISORY / Advisory | ПОПЕРЕДЖЕННЯ / Попередження |
| SECURITY ADVISORY | ПОПЕРЕДЖЕННЯ ПРО БЕЗПЕКУ |
| VOICE PHISHING | ГОЛОСОВИЙ ФІШИНГ |
| SINGLE SIGN-ON | СИСТЕМА ЄДИНОГО ВХОДУ |
| SSO | SSO (the acronym is never translated or transliterated) |
| COMPROMISE CONFIRMED | КОМПРОМЕТАЦІЮ ПІДТВЕРДЖЕНО |
| UNDER INVESTIGATION | ТРИВАЄ РОЗСЛІДУВАННЯ |
| PATCHING URGED | РЕКОМЕНДУЮТЬ ВСТАНОВИТИ ОНОВЛЕННЯ |
| credit unions (after a number) | кредитних спілок (кредитна спілка / кредитні спілки) |
| malware channel "fake site" | підроблений сайт |
| FBI / Europol / Interpol (UA image only, wherever drawn) | ФБР / Європол / Інтерпол |
| OS (weekly recap tile) | ОС |
| firewalls (end of support) | Брандмауери (the line starts with it: "Брандмауери Gen 6") |
| US DOJ | Міністерство юстиції США where the tag sets it at >= 38 px (and in alt text); else Мін'юст США |
| TROJANIZED | ТРОЯНІЗОВАНО (status); ТРОЯНІЗОВАНИЙ before a noun; never generic "infected" wording |
| $40.5M | 40,5 млн дол. (currency after the amount, non-breaking spaces) |

Context decides some words (never one blanket replacement):

- PROOF OF CONCEPT: ДЕМОНСТРАЦІЯ КОНЦЕПЦІЇ for a researcher's demonstration;
  Є PoC-ЕКСПЛОЙТ only when the sources name exploit code ("PoC exploits", "the
  exploits ... are proofs of concept"). The English badge is the same.
- ALLEGED (a breach only claimed): ЗАЯВА ПРО ЗЛАМ, or ЗАЯВА ПРО ВИТІК when the
  sources speak of a leak: a claim attributed to someone, not a verdict.
- FIXED IN: ВИПРАВЛЕНО В, or ВИПРАВЛЕНО У before a version read with в/ф
  ("v2.4", "8.1") (`labels.fixed_in`).
- ZERO-DAY: ВРАЗЛИВІСТЬ НУЛЬОВОГО ДНЯ (cover kicker); the compact weekly flag
  keeps 0-DAY.
- Affected or notified people keep who they are: повідомлені клієнти,
  постраждалі працівники, повідомлених водіїв ... in the number's form.
- ARRESTED: ЗАТРИМАНО (police took suspects into custody); ЗААРЕШТОВАНО only
  when the sources describe a formal arrest (remand, a court's custody order,
  "заарештував", "запобіжний захід") (`labels.arrest_key`).
- NOTICE OF SUSPICION (Ukrainian «повідомлення про підозру»): ПІДОЗРА on the
  UA image, never ОБВИНУВАЧЕНО, which stays for a real indictment (O100).
- Source qualifiers are never dropped: "40 Irish credit unions" -> "40
  ірландських кредитних спілок", the adjective agreeing with the noun and the
  number (`labels.qualified`). A qualifier not in `labels.QUALIFIERS` raises
  (the UA image is not made) rather than being omitted or drawn in English.
- Figures keep their value and take Ukrainian digit grouping: 40,000 -> 40 000
  (non-breaking space), 37.6M -> 37,6 млн, $40.5M -> 40,5 млн дол. CVE ids and
  versions are not figures and stay as they are. On a report cover a wider
  Ukrainian figure that would reach under the name is set below its descenders.
- Numbers: a noun after a figure takes the form the number decides
  (`labels.plural`, `labels.count`, `Doc.n`): 1, 21, 101 -> вразливість;
  2-4, 22-24 -> вразливості; 0, 5-20, 11-14, 25-30 -> вразливостей; after
  млн/тис./млрд always the genitive plural (2 млн записів); a fraction takes
  the genitive singular (2,5 вразливості). After "до" the genitive: до 21 року,
  до 2 років.

Further terminology changes need editorial approval; proposals are listed in
the review that went with the release candidate, not applied.

## Which image an edition shows

`MediaStore.illustration_for_member(fingerprint, locale)`, behind
`CYBERALERTX_MEDIA_LOCALIZED_IMAGES`:

| Switch | EN edition | UA edition |
|---|---|---|
| off (default) | the shared/English image, as before | the same image, as before |
| on | the English image | its `illus:<story>:ua` image; else text-free V2/V3 artwork; else **none** (the neutral fallback mark, never English renderer words) |

The API adds `media.illustrations: {en, ua}` (`media.illustration` stays the
English one). Every consumer takes its edition's block
(`edition_illustration` / `editionIllustration`): homepage hero and cards,
topic pages, article page and its credit, Open Graph image and branded card
art, Telegram (EN channel EN image, UA channel UA image; a UA job without a UA
image waits like any job without its illustration), Threads (per account),
the edition hash and the publisher's readiness probe. Alt text is per image:
the UA image's Ukrainian alt quotes its Ukrainian labels, and the consistency
check compares Cyrillic quotes for a UA image.

Turning the switch on changes the Threads evidence digest of stories whose UA
image differs, so their pending Threads drafts are re-checked (and, if needed,
re-drafted) once.

## Lifecycle

- A new or redrawn V4.1 image gets its UA twin in the same media run.
- Existing images get one only through `tools.media localize` (no automatic
  backfill).
- When a story's English image is redrawn and no twin can match it (its scene
  is not localized, or it is no longer V4.1), the old twin becomes
  `superseded`: kept, its URL still served, never chosen for a page.
- Old files, URLs and asset ids are never removed.

## Migration

```bash
python -m cyberalertx.tools.media localize                 # dry run: what would be created
python -m cyberalertx.tools.media localize --apply         # all live stories
python -m cyberalertx.tools.media localize --apply --limit 20 --story s:<key>   # in batches / one story
```

A twin is made only when the stored English image is what the current code
draws for the story (same inputs hash), so both match. Then set
`CYBERALERTX_MEDIA_LOCALIZED_IMAGES=1` (read by the API on start). Rollback:
set it back to 0 (every edition shows the shared image again; the twins stay).

Coverage on the 26 Nov data (132 live stories with an image): every one with
a V4.1 image gets a UA record (114), and the 18 V2/V3 images (text-free) stay
shared; no live story waits for a scene. A scene added later starts without a UA image: add its
labels to `labels.UA` (nouns after a number to `labels.FORMS`), route its words
through `doc.t` / `doc.n`, add it to `LOCALIZED_SCENES`, then run `localize`
again.
