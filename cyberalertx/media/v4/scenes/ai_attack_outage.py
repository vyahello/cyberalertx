"""A named organisation offline after an attack its headline calls AI-powered.

What the sources state, and nothing more: who was hit (the headline's own
subject), that the attack was AI-powered (with the tool's name only when the
headline gives it) and what is down. So the picture is the victim, dark and
unplugged: a hospital for a healthcare provider, a browser window when only
the website is down, a cloud when cloud services were suspended, an office
building otherwise. No pentest wording, no attack steps, no stolen data.

The drawing says OFFLINE; the picture shows why it matters: the plug lies
pulled out of its socket, because these organisations took systems down.
"""
from __future__ import annotations

import random
import re

from .. import type as T
from ..brief import EditorialBrief
from ..kit import Box, Doc, background, f, vignette
from . import scene
from ._editorial import fit_size

_KICKER = "AI-POWERED ATTACK"
#: The headline's subject: capitalised words before its first verb.
_SUBJECT = re.compile(r"^((?:[A-Z][\w&.'’-]*)(?: (?:of|and|the|for|&|[A-Z][\w&.'’-]*)){0,5}) (?=[a-zа-яіїєґ])")
_HEALTH = re.compile(r"\bhealth(?:care)?\b|\bhospitals?\b|\bclinics?\b|лікарн|медичн", re.I)
_SITE = re.compile(r"\b(?:web)?sites? (?:is |was |has been |have been )?(?:taken |still )?offline\b|"
                   r"\btak(?:en|es|ing) its (?:web)?site\b|сайт\w* (?:не працю|недоступн|вимкн)", re.I)
_CLOUD = re.compile(r"\bcloud (?:\w+ )?(?:services?|environments?|platform)\b|хмарн\w* (?:сервіс|послуг|середовищ)", re.I)

_DARK, _EDGE = "#1A2338", "#3A4A6B"


def victim(brief: EditorialBrief) -> str:
    """"Orlando Health confirms ..." -> "Orlando Health"; "" when the headline
    does not open with a name the drawing can set."""
    m = _SUBJECT.match(brief.headline or "")
    name = m.group(1).strip() if m else ""
    if not name or re.match(r"(?:AI|Hackers?|Attackers?|Cyberattack|Hospital|Report)\b", name):
        return ""
    return name if T.supported(name, "display") == name else ""


def tool(brief: EditorialBrief) -> str:
    """The attack tool's name, only from the headline."""
    return "ARTEX" if re.search(r"\bARTEX\b", brief.headline or "", re.I) else ""


def subject(brief: EditorialBrief) -> str:
    """What is dark in the picture: "site", "cloud", "hospital" or "office"."""
    text = brief.text or ""
    if _SITE.search(text):
        return "site"
    if _CLOUD.search(text):
        return "cloud"
    return "hospital" if _HEALTH.search(f"{brief.headline} {text}") else "office"


def state(brief: EditorialBrief) -> str:
    return {"site": "WEBSITE OFFLINE", "cloud": "CLOUD SERVICES SUSPENDED"}.get(subject(brief), "SYSTEMS OFFLINE")


def _lines(name: str, max_w: float) -> tuple[list[str], float]:
    """The name on one to three lines at the largest size that fits."""
    words = name.split()
    best: tuple[float, list[str]] = (0.0, [name])
    for n in range(1, min(3, len(words)) + 1):
        for cuts in _splits(len(words), n):
            rows = [" ".join(words[a:b]) for a, b in cuts]
            size = min(fit_size(r, 138 if n < 3 else 104, max_w) for r in rows)
            if size > best[0] + 1:
                best = (size, rows)
    return best[1], best[0]


def _splits(n: int, k: int) -> list[list[tuple[int, int]]]:
    if k == 1:
        return [[(0, n)]]
    return [[(0, i), *[(a + i, b + i) for a, b in rest]] for i in range(1, n - k + 2) for rest in _splits(n - i, k - 1)]


def _power(doc: Doc, cx: float, cy: float, r: float, col: str, sw: float) -> None:
    doc.path(f"M{f(cx - r * 0.62)} {f(cy - r * 0.62)}A{f(r * 0.88)} {f(r * 0.88)} 0 1 0 {f(cx + r * 0.62)} "
             f"{f(cy - r * 0.62)}", stroke=col, sw=sw)
    doc.path(f"M{f(cx)} {f(cy - r * 1.05)}V{f(cy - r * 0.1)}", stroke=col, sw=sw)


def _block(doc: Doc, x: float, base: float, w: float, h: float, cols: int, rows: int, lit: set[int]) -> None:
    """One dark building volume with its windows; `lit` ones keep an emergency light."""
    doc.shadow(x, base - h, w, h, 6, 1.0)
    doc.rect(x, base - h, w, h, doc.lin([(0, "#222D47", 1), (1, _DARK, 1)]), 6, stroke=_EDGE, sw=2.5)
    gx, gy = w / (cols + 0.6), (h - 60) / (rows + 0.4)
    for r in range(rows):
        for c in range(cols):
            on = r * cols + c in lit
            doc.rect(x + gx * (c + 0.45), base - h + 34 + gy * r, gx * 0.68, gy * 0.56, "#FBBF24" if on else "#0B101C", 3,
                     stroke="" if on else "#2A3650", sw=1.2, opacity=0.85 if on else 1.0)


def _building(doc: Doc, hospital: bool, rng: random.Random) -> tuple[float, float]:
    """The victim's building, lights out. Returns where its power cable starts."""
    base = 742.0
    doc.glow(1190, 420, 420, 300, "#4C6FFF", 0.10)
    doc.rect(840, base, 700, 6, _EDGE, 3, opacity=0.8)
    if hospital:
        _block(doc, 868, base, 190, 270, 3, 4, set())
        _block(doc, 1326, base, 190, 270, 3, 4, set())
        _block(doc, 1036, base, 312, 470, 5, 6, {rng.randrange(20, 30)})
        # the roof sign every hospital has: a white H on a plate (not the Red Cross emblem)
        doc.rect(1137, 170, 110, 110, "#E8EDF5", 14)
        for x in (1163, 1207):
            doc.rect(x, 192, 14, 66, "#1D3A8A", 2)
        doc.rect(1163, 218, 58, 14, "#1D3A8A", 2)
        doc.rect(1140, base - 74, 104, 74, "#0B101C", 4, stroke=_EDGE, sw=2)     # the entrance, closed
        doc.line((1192, base - 74), (1192, base), _EDGE, 2)
    else:
        _block(doc, 880, base, 200, 330, 3, 5, set())
        _block(doc, 1300, base, 200, 270, 3, 4, set())
        _block(doc, 1056, base, 270, 520, 4, 8, {rng.randrange(16, 28)})
        doc.rect(1146, base - 66, 90, 66, "#0B101C", 4, stroke=_EDGE, sw=2)
    return 900.0, base


def _site(doc: Doc) -> tuple[float, float]:
    """A browser window that shows nothing but a power mark."""
    b = Box(850, 170, 670, 470)
    doc.shadow(b.x, b.y, b.w, b.h, 18, 1.4)
    doc.rect(b.x, b.y, b.w, b.h, "#0E1424", 18, stroke=_EDGE, sw=3)
    doc.rect(b.x, b.y, b.w, 62, "#1C2740", 18)
    doc.rect(b.x, b.y + 40, b.w, 22, "#1C2740")
    for i in range(3):
        doc.circle(b.x + 34 + i * 28, b.y + 31, 8, "#4A5A7C")
    doc.rect(b.x + 128, b.y + 17, b.w - 164, 28, "#0E1424", 14)
    _power(doc, b.cx, b.y + 270, 92, "#7D8AA3", 18)
    doc.path(f"M{f(b.cx - 60)} {f(b.b)}V{f(b.b + 60)}H{f(b.cx + 60)}V{f(b.b)}", fill=_DARK, stroke=_EDGE, sw=3)
    doc.rect(b.cx - 150, b.b + 60, 300, 18, _DARK, 9, stroke=_EDGE, sw=3)
    return b.cx - 150, b.b + 69


def _cloud(doc: Doc) -> tuple[float, float]:
    """An unlit cloud over the racks that ran it."""
    cx, cy, s = 1190.0, 330.0, 1.35
    d = (f"M{f(cx - 230 * s)} {f(cy + 90 * s)}A{f(90 * s)} {f(90 * s)} 0 0 1 {f(cx - 170 * s)} {f(cy - 40 * s)}"
         f"A{f(130 * s)} {f(130 * s)} 0 0 1 {f(cx + 60 * s)} {f(cy - 90 * s)}"
         f"A{f(110 * s)} {f(110 * s)} 0 0 1 {f(cx + 200 * s)} {f(cy - 10 * s)}"
         f"A{f(100 * s)} {f(100 * s)} 0 0 1 {f(cx + 230 * s)} {f(cy + 90 * s)}Z")
    doc.path(d, fill="#000000", opacity=0.45, extra=f' transform="translate(8 26)" filter="{doc.blur(20)}"')
    doc.path(d, fill=doc.lin([(0, "#26324E", 1), (1, _DARK, 1)]), stroke=_EDGE, sw=4)
    _power(doc, cx, cy + 6, 78, "#7D8AA3", 16)
    for k, x in enumerate((960.0, 1130.0, 1300.0)):
        doc.line((x + 60, cy + 90 * s), (x + 60, 560), _EDGE, 4, dash="4 14")
        doc.shadow(x, 560, 120, 182, 8, 0.8)
        doc.rect(x, 560, 120, 182, _DARK, 8, stroke=_EDGE, sw=2.5)
        for r in range(4):
            doc.rect(x + 14, 580 + r * 38, 92, 24, "#0B101C", 4, stroke="#2A3650", sw=1.2)
            doc.circle(x + 94, 592 + r * 38, 4, "#FF5A4F" if (k, r) == (1, 1) else "#33405C")
    return 960.0, 736.0


def _unplugged(doc: Doc, start: tuple[float, float], warn: str) -> None:
    """The cable from the subject to its plug, pulled out of the wall socket."""
    x0, y0 = start
    px, py = 566.0, 782.0
    doc.path(f"M{f(x0)} {f(y0 - 6)}C{f(x0 - 90)} {f(y0 + 96)} {f(px + 170)} {f(py + 44)} {f(px + 74)} {f(py)}", stroke="#000",
             sw=18, opacity=0.35, extra=f' transform="translate(4 12)" filter="{doc.blur(6)}"')
    doc.path(f"M{f(x0)} {f(y0 - 6)}C{f(x0 - 90)} {f(y0 + 96)} {f(px + 170)} {f(py + 44)} {f(px + 74)} {f(py)}", stroke="#5B6B8C",
             sw=13)
    doc.rect(px, py - 34, 78, 68, "#C9D3E6", 14)                                    # the plug
    doc.rect(px + 60, py - 20, 26, 40, "#8E9BB5", 8)
    for dy in (-17, 11):
        doc.rect(px - 40, py + dy, 42, 9, "#E8EDF5", 3)
    sx = 384.0                                                                      # the socket
    doc.shadow(sx, py - 56, 112, 112, 18, 0.6)
    doc.rect(sx, py - 56, 112, 112, "#1C2740", 18, stroke=_EDGE, sw=3)
    for dy in (-17, 11):
        doc.rect(sx + 64, py + dy - 1, 30, 11, "#070B14", 4)
    for dx, dy in ((8, -44), (24, -36), (8, 44), (24, 36)):                         # the gap
        doc.line((sx + 112 + dx, py + dy * 0.8), (sx + 112 + dx + (6 if dx > 10 else 0), py + dy * 1.25), warn, 4, opacity=0.9)


@scene("ai_attack_outage")
def ai_attack_outage(doc: Doc, brief: EditorialBrief, rng: random.Random) -> None:
    p = doc.pal
    background(doc, light=(0.72, 0.3))
    what = subject(brief)
    start = _site(doc) if what == "site" else _cloud(doc) if what == "cloud" else _building(doc, what == "hospital", rng)
    _unplugged(doc, start, p.warn)

    # who, and what is down: one kicker, the name, one status
    named = tool(brief)
    kicker = doc.t(_KICKER) + (f": {named}" if named else "")
    doc.rect(90, 118, 56, 7, p.danger)
    doc.text(kicker, 90, 170, fit_size(kicker, 32, 600, "ui_bold"), p.danger, "ui_bold", tracking=3)
    y = 196.0
    name = victim(brief)
    if name:
        rows, size = _lines(name, 690)
        for row in rows:
            y += T.cap_height(size, "display") + (24 if row == rows[0] else size * 0.36)
            doc.text(row, 86, y, size, p.ink, "display", tracking=-size * 0.012)
    label = doc.t(state(brief))
    size = fit_size(label, 44, 520, "ui_bold")
    w = T.measure(label, size, "ui_bold", 2) + 122
    doc.rect(90, y + 44, w, 82, p.warn, 14)
    _power(doc, 90 + 46, y + 44 + 43, 21, "#17120A", 6)
    doc.text(label, 90 + 88, y + 44 + 41 + T.cap_height(size, "ui_bold") / 2, size, "#17120A", "ui_bold", tracking=2)
    doc.focus = Box(60, 60, 1480, 830)
    vignette(doc, 0.35)


def alt_for(brief: EditorialBrief) -> tuple[str, str]:
    from ..labels import tr
    what, name, named = subject(brief), victim(brief), tool(brief)
    en_what = {"site": "a blank browser window with a power symbol", "cloud": "an unlit cloud above dark server racks",
               "hospital": "a hospital with its lights out", "office": "an office building with its lights out"}[what]
    ua_what = {"site": "порожнє вікно браузера зі знаком живлення", "cloud": "темна хмара над вимкненими серверами",
               "hospital": "лікарня з вимкненим світлом", "office": "офісна будівля з вимкненим світлом"}[what]
    kick = _KICKER + (f": {named}" if named else "")
    kick_ua = tr(_KICKER, brief.locale) + (f": {named}" if named else "")
    st, st_ua = state(brief), tr(state(brief), brief.locale)
    en = (f"Illustration: {en_what} and its power cable unplugged, labelled '{kick}'"
          + (f", '{name}'" if name else "") + f" and '{st}'.")
    ua = (f"Ілюстрація: {ua_what} та від'єднаний кабель живлення, написи «{kick_ua}»"
          + (f", «{name}»" if name else "") + f" і «{st_ua}».")
    return en, ua
