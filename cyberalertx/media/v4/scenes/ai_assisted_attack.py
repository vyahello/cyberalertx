"""A public body hit by an attack the sources suspect was AI-assisted.

What the sources state, and nothing more: an institution (a government
department) and its online service were attacked or compromised; the use of AI
tools is suspected, not established. So the picture is the institution (a
generic public building, no crest or flag) and its digital service, a breach
mark only when the sources say the body was compromised, and the AI element
kept small and marked as uncertain: a dashed outline and a dashed link, never
a tool name, never stolen data, never technical attack steps.

Text is short: one kicker ("SUSPECTED AI-ASSISTED ATTACK") and the body's own
short name when the sources give it ("Department for Work and Pensions (DWP)"
-> "DWP"). The headline is not repeated.
"""
from __future__ import annotations

import random
import re

from .. import type as T
from ..brief import EditorialBrief
from ..kit import H, W, Box, Doc, background, f, icon, vignette
from . import scene
from ._editorial import fit_size, grid

_KICKER = "SUSPECTED AI-ASSISTED ATTACK"
_BODY = re.compile(r"\b(?:department|ministry|agency|council|office|service|authority|commission|inspectorate)\b"
                   r"[^().]{0,70}\(([a-z]{2,6})\)")
_COMPROMISED = re.compile(r"\bcompromised\b|\bbreach(?:ed)?\b|\bhacked\b|\bwas (?:hit|attacked)\b|зламал|зламан|"
                          r"скомпрометов")


def body_name(brief: EditorialBrief) -> str:
    """The attacked body's short name as the sources give it in brackets, e.g.
    "the Department for Work and Pensions (DWP)" -> "DWP"; else ""."""
    m = _BODY.search(brief.text or "")
    return m.group(1).upper() if m else ""


def compromised(brief: EditorialBrief) -> bool:
    return _COMPROMISED.search(brief.text or "") is not None


def _building(doc: Doc, cx: float, base: float, w: float, line: str, fill: str) -> Box:
    """A generic public building: steps, columns, entablature and pediment."""
    h = w * 0.62
    top = base - h
    for k in range(3):                                   # steps
        sw = w + 60 - k * 22
        doc.rect(cx - sw / 2, base - 16 * (k + 1), sw, 16, fill, 2, stroke=line, sw=1.5)
    floor = base - 48
    ent = top + h * 0.30
    doc.rect(cx - w / 2, ent, w, h * 0.10, fill, 2, stroke=line, sw=1.5)          # entablature
    cols = 6
    span = w * 0.86
    for i in range(cols):                                # columns
        x = cx - span / 2 + i * span / (cols - 1)
        doc.rect(x - w * 0.028, ent + h * 0.10, w * 0.056, floor - (ent + h * 0.10), fill, 1, stroke=line, sw=1.5)
        doc.rect(x - w * 0.04, ent + h * 0.10, w * 0.08, 8, line, 1, opacity=0.7)
    doc.poly([(cx - w / 2 - 14, ent), (cx, top), (cx + w / 2 + 14, ent)], fill, stroke=line, sw=1.5)  # pediment
    return Box(cx - w / 2, top, w, base - top)


def _service(doc: Doc, b: Box, accent: str, danger: str, hit: bool, rng: random.Random) -> None:
    """The body's online service: a plain form page, marked when compromised."""
    p = doc.pal
    doc.shadow(b.x, b.y, b.w, b.h, 14, 1.1)
    doc.rect(b.x, b.y, b.w, b.h, p.surface, 14, stroke=danger if hit else p.line, sw=3 if hit else 1.5)
    doc.rect(b.x, b.y, b.w, 44, p.surface2, 14)
    doc.rect(b.x, b.y + 30, b.w, 14, p.surface2)
    for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        doc.circle(b.x + 22 + i * 18, b.y + 22, 5.5, c, opacity=0.85)
    doc.rect(b.x + 28, b.y + 70, b.w * 0.46, 14, p.muted, 7, opacity=0.8)          # page title
    for k in range(3):                                                              # form fields
        y = b.y + 112 + k * 52
        doc.rect(b.x + 28, y, b.w * 0.3, 9, p.muted, 4, opacity=0.6)
        doc.rect(b.x + 28, y + 16, b.w - 56, 24, p.surface2, 6, stroke=p.line, sw=1)
    doc.rect(b.x + 28, b.b - 58, b.w * 0.34, 34, accent, 8, opacity=0.9)            # submit
    if hit:
        cx, cy = b.r - 54, b.y + 92
        for _ in range(4):
            d = f"M{f(cx)} {f(cy)}"
            x, y = cx, cy
            for _ in range(3):
                x += rng.uniform(-46, 20)
                y += rng.uniform(14, 40)
                d += f"L{f(x)} {f(y)}"
            doc.path(d, stroke=danger, sw=3.5, opacity=0.9)
        doc.glow(cx, cy, 70, 70, danger, 0.35)
        doc.circle(cx, cy, 30, danger)
        icon(doc, "warn", cx, cy - 1, 34, "#FFFFFF", 2.6)


def _ai_motif(doc: Doc, cx: float, cy: float, s: float, color: str, rng: random.Random) -> list[tuple[float, float]]:
    """A small node graph in a dashed chip outline: AI, marked as uncertain."""
    doc.add(f'<rect x="{f(cx - s)}" y="{f(cy - s)}" width="{f(2 * s)}" height="{f(2 * s)}" rx="{f(s * 0.22)}" '
            f'fill="none" stroke="{color}" stroke-width="3" stroke-dasharray="10 8" opacity="0.75"/>')
    for k in range(4):                                   # chip pins, dashed side
        for side in (-1, 1):
            x = cx - s * 0.6 + k * s * 0.4
            doc.line((x, cy + side * s), (x, cy + side * (s + 16)), color, 3, opacity=0.5)
    pts = [(cx + rng.uniform(-0.62, 0.62) * s, cy + rng.uniform(-0.62, 0.62) * s) for _ in range(7)]
    for i, a in enumerate(pts):
        for b in pts[i + 1:]:
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) < s * 0.9:
                doc.line(a, b, color, 2, opacity=0.55)
    for x, y in pts:
        doc.circle(x, y, 7, color, opacity=0.85)
    return pts


@scene("ai_assisted_attack")
def ai_assisted_attack(doc: Doc, brief: EditorialBrief, rng: random.Random) -> None:
    p = doc.pal
    background(doc, light=(0.62, 0.3))
    grid(doc, 60, 0.12)
    hit = compromised(brief)
    name = body_name(brief)

    # left: the kicker and the body's short name (no headline)
    doc.rect(90, 128, 56, 7, p.warn)
    kicker = doc.t(_KICKER)
    ksize = fit_size(kicker, 30, 720, "ui_bold")
    doc.text(kicker, 90, 178, ksize, p.warn, "ui_bold", tracking=4)
    if name:
        size = fit_size(name, 170, 520)
        doc.text(name, 84, 190 + T.cap_height(size, "display") + 24, size, p.ink, "display", tracking=-size * 0.01)

    # right: the institution and, in front of it, its online service
    bld = _building(doc, 930, 760, 560, p.line, p.surface2)
    svc = Box(1110, 470, 400, 300)
    _service(doc, svc, p.accent, p.danger, hit, rng)

    # the AI element: small, uncertain, linked by a dashed line to the service
    ax, ay = 470.0, 640.0
    _ai_motif(doc, ax, ay, 74, "#B69CFF", rng)
    doc.path(f"M{f(ax + 96)} {f(ay)}C{f(ax + 230)} {f(ay)} {f(svc.x - 150)} {f(svc.cy + 20)} {f(svc.x - 8)} "
             f"{f(svc.cy + 20)}", stroke="#B69CFF", sw=3, opacity=0.7, extra=' stroke-dasharray="12 10"')
    doc.focus = Box(60, 80, 1480, 760)
    vignette(doc, 0.35)
    _ = (bld, W, H)


def alt_for(brief: EditorialBrief) -> tuple[str, str]:
    """The picture as drawn: building, service (marked when compromised), the
    dashed AI motif, the kicker and the body's name when shown."""
    from ..labels import tr
    name = body_name(brief)
    hit = compromised(brief)
    loc = brief.locale
    en = ("Illustration: a government building and its online public service"
          + (" marked as compromised" if hit else "")
          + f", with a faint AI motif linked by a dashed line, labelled '{_KICKER}'"
          + (f" and '{name}'" if name else "") + ".")
    ua = ("Ілюстрація: будівля державної установи та її онлайн-сервіс"
          + (" з позначкою злому" if hit else "")
          + f", поруч — ледь помітний символ ШІ, з'єднаний пунктиром, напис «{tr(_KICKER, loc)}»"
          + (f" і «{name}»" if name else "") + ".")
    return en, ua
