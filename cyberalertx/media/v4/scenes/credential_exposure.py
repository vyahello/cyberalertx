"""An exposed credentials data set: a database left unlocked, its records
spilling out as login and password rows (placeholders and masked dots only,
never real-looking data), and, among those records, a stack of documents.

Every figure and condition is the source's own and is drawn in the source's
form ("nearly 2 billion", "about 400 thousand"), so the two quantities stay
distinct: the documents are drawn inside the same spill, marked "among them",
as the source says ("Серед них"), and never as more logins. The conditions
(open access, no password, no encryption) are drawn only when the source
states them. No attacker, no theft arrow: the story is an exposure.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from .. import type as T
from ..brief import EditorialBrief
from ..kit import Box, Doc, background, pill
from . import scene
from ._editorial import fit_size

_HEDGE = {"майже": "NEARLY", "nearly": "NEARLY", "almost": "NEARLY", "близько": "ABOUT", "about": "ABOUT",
          "around": "ABOUT", "приблизно": "ABOUT", "понад": "OVER", "over": "OVER", "more than": "OVER"}
_UNIT = {"млрд": "BILLION", "billion": "BILLION", "млн": "MILLION", "million": "MILLION",
         "тис": "THOUSAND", "thousand": "THOUSAND"}
_UNIT_UA = {"BILLION": "млрд", "MILLION": "млн", "THOUSAND": "тис."}
_HEDGE_UA = {"NEARLY": "майже", "ABOUT": "близько", "OVER": "понад"}
_HEDGE_EN = {"NEARLY": "nearly", "ABOUT": "about", "OVER": "over"}
_NUM = r"(\d+(?:[.,]\d+)?)\s*(млрд|billion|млн|million|тис\.?|thousand)"
_HEDGE_RX = r"(майже|nearly|almost|близько|about|around|приблизно|понад|over|more than)?\s*"


def _figure(text: str, noun: str) -> tuple[str, str, str] | None:  # (hedge, number, unit)
    """(hedge, number, unit) for the figure the source gives right before `noun`. A headline often
    rounds ("2 млрд паролів") where the body is precise ("Майже 2 млрд"): the hedged form wins."""
    found = list(re.finditer(_HEDGE_RX + _NUM + r"\s+(?:\w+\s+){0,2}?(?:" + noun + r")", text, re.I))
    if not found:
        return None
    m = next((x for x in found if x.group(1)), found[0])
    hedge = _HEDGE.get((m.group(1) or "").lower(), "")
    unit = _UNIT[m.group(3).lower().rstrip(".")]
    return hedge, m.group(2), unit


Figure = tuple[str, str, str]


@dataclass(frozen=True)
class _Facts:
    creds: Figure | None
    docs: Figure | None
    among: bool
    conditions: list[str] = field(default_factory=list)


def _facts(brief: EditorialBrief) -> _Facts:
    t = f"{brief.headline}\n{brief.text}"
    creds = _figure(t, r"логін\w*|logins?|парол\w*|passwords?|credentials?|облікових")
    docs = _figure(t, r"документ\w*|documents?|досьє|dossiers?")
    among = re.search(r"серед них|among them|including", t, re.I) is not None
    conditions = []
    if re.search(r"відкритому доступі|open access|publicly (?:accessible|exposed)|unprotected|без захисту", t, re.I):
        conditions.append("OPEN ACCESS")
    if re.search(r"без пароля|without (?:a )?password|no password", t, re.I):
        conditions.append("NO PASSWORD")
    if re.search(r"(?:без|та|і)\s+шифрування|without encryption|unencrypted|no encryption", t, re.I):
        conditions.append("NO ENCRYPTION")
    return _Facts(creds, docs, among, conditions)


def _en(fig: tuple[str, str, str]) -> str:
    hedge, n, unit = fig
    return " ".join(x for x in (_HEDGE_EN.get(hedge, ""), n, unit.lower()) if x)


def _ua(fig: tuple[str, str, str]) -> str:
    hedge, n, unit = fig
    return " ".join(x for x in (_HEDGE_UA.get(hedge, ""), n.replace(".", ","), _UNIT_UA[unit]) if x)


def _head(doc: Doc, fig: Figure) -> str:
    """The figure as drawn: "NEARLY 2 BILLION"; Ukrainian "МАЙЖЕ 2 МЛРД"."""
    hedge, n, unit = fig
    if doc.locale == "en":
        return " ".join(x for x in (hedge, n, unit) if x)
    return " ".join(x for x in (doc.t(hedge) if hedge else "", n.replace(".", ","), doc.t(unit)) if x)


def alt_for(brief: EditorialBrief) -> tuple[str, str]:
    fx = _facts(brief)
    cond = [c.lower() for c in fx.conditions]
    open_en = " (" + ", ".join(c.replace("open access", "open to anyone") for c in cond) + ")" if cond else ""
    en = f"Illustration: an unlocked database{open_en} spilling masked login and password rows"
    ua_cond = {"open access": "у відкритому доступі", "no password": "без пароля", "no encryption": "без шифрування"}
    open_ua = " (" + ", ".join(ua_cond[c] for c in cond) + ")" if cond else ""
    ua = f"Ілюстрація: незахищена база даних{open_ua}, з якої висипаються приховані рядки логінів і паролів"
    if fx.creds:
        en += f", captioned {_en(fx.creds)} logins and passwords"
        ua += f", з підписом «{_ua(fx.creds)} логінів і паролів»"
    if fx.docs:
        rel_en = "; among them, " if fx.among else "; beside them, "
        rel_ua = "; серед них — " if fx.among else "; поруч — "
        en += f"{rel_en}a stack of {_en(fx.docs)} documents"
        ua += f"{rel_ua}стос із {_ua(fx.docs)} документів"
    return en + ".", ua + "."


def _database(doc: Doc, cx: float, top: float, w: float) -> None:
    p = doc.pal
    rx, ry, seg = w / 2, 34.0, 96.0
    for k in range(3):
        y = top + 40 + k * seg
        doc.rect(cx - rx, y, w, seg, p.surface, 0, stroke=p.line, sw=3)
        doc.add(f'<ellipse cx="{cx:.1f}" cy="{y + seg:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{p.surface2}" '
                f'stroke="{p.line}" stroke-width="3"/>')
        doc.circle(cx + rx - 50, y + seg / 2 + 6, 9, p.warn)
    # the lid, lifted off and tilted: nothing holds the records in
    doc.add(f'<g transform="rotate(-14 {cx - rx:.1f} {top + 10:.1f})"><ellipse cx="{cx:.1f}" cy="{top:.1f}" '
            f'rx="{rx:.1f}" ry="{ry:.1f}" fill="{p.surface2}" stroke="{p.line}" stroke-width="3"/></g>')
    doc.add(f'<ellipse cx="{cx:.1f}" cy="{top + 40:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="#0B0E12" '
            f'stroke="{p.line}" stroke-width="3"/>')
    # an open padlock above the lid
    lx, ly = cx - rx + 40, top - 130
    doc.rect(lx, ly + 54, 78, 64, p.warn, 10)
    doc.path(f"M{lx + 16:.1f} {ly + 54:.1f}V{ly + 24:.1f}a23 23 0 0 1 46 0V{ly + 12:.1f}", stroke=p.warn, sw=12)


def _row(doc: Doc, x: float, y: float, w: float, op: float) -> None:
    p = doc.pal
    doc.rect(x, y, w, 46, p.surface, 10, stroke=p.line, sw=2, opacity=op)
    doc.rect(x + 18, y + 17, w * 0.34, 12, p.muted, 6, opacity=op)
    for k in range(7):
        doc.circle(x + w * 0.48 + k * 26, y + 23, 7, p.danger, opacity=op)


def _documents(doc: Doc, x: float, y: float) -> None:
    for k in range(4, -1, -1):
        dx, dy = k * 14, -k * 14
        doc.rect(x + dx, y + dy, 210, 270, "#F3EFE6", 8, stroke="#B8AE98", sw=2)
    # a generic profile sheet: a blank photo square and placeholder lines, no data
    doc.rect(x + 22, y + 26, 62, 74, "#D6CDBA", 4)
    for j in range(3):
        doc.rect(x + 100, y + 32 + j * 22, 86, 10, "#B8AE98", 5)
    for j in range(4):
        doc.rect(x + 22, y + 130 + j * 26, 166, 10, "#B8AE98", 5)


@scene("credential_exposure")
def credential_exposure(doc: Doc, brief: EditorialBrief, rng: random.Random) -> None:
    p = doc.pal
    background(doc, light=(0.35, 0.15))
    fx = _facts(brief)
    _database(doc, 330.0, 380.0, 360.0)
    # the spill: rows of masked credentials, thinning out as they go
    for k in range(9):
        _row(doc, 600 + k * 6, 190 + k * 64, 520, 1 - k * 0.08)
    if fx.creds:
        head = _head(doc, fx.creds)
        size = fit_size(head, 58, 600, "display")
        doc.text(head, 600, 70 + T.cap_height(size, "display"), size, p.ink, "display")
        doc.text(doc.t("LOGINS AND PASSWORDS"), 604, 70 + T.cap_height(size, "display") + 44, 24, p.muted, "ui_bold",
                 tracking=3)
    if fx.docs:
        dx, dy = 1230.0, 330.0
        if fx.among:
            doc.path(f"M{dx - 30:.1f} {dy - 70:.1f}h-34v330h34", stroke=p.accent, sw=5)
            doc.text(doc.t("AMONG THEM"), dx, dy - 96, 22, p.accent, "ui_bold", tracking=3)
        _documents(doc, dx, dy)
        head = _head(doc, fx.docs)
        size = fit_size(head, 34, 320, "display")
        base = dy + 300 + T.cap_height(size, "display")
        doc.text(head, dx, base, size, p.ink, "display")
        doc.text(doc.t("DOCUMENTS"), dx, base + 36, 22, p.muted, "ui_bold", tracking=3)
    x = 140.0
    for c in fx.conditions:
        b = pill(doc, x, 800.0, doc.t(c), fg="#0B0E12", bg=p.warn, size=22, font="ui_bold", pad=14)
        x = b.r + 18
    doc.focus = Box(100, 50, 1460, 821)
    _ = rng
