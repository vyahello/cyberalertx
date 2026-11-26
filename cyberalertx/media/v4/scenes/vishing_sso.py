"""Voice phishing aimed at single sign-on: a phone on an incoming call, the
call's path to an SSO sign-in card whose password field is what the caller
is after, and the work apps that sign-in is linked to.

What it does not draw, on purpose: no app marked as compromised, no lock
broken, no "access everything" arrow. The sources report a campaign that
targets SSO credentials; what an attacker could reach with one depends on that
account's permissions, which they do not report. The apps are therefore drawn
neutral and only linked to the sign-in. The caller is not named on the phone;
the group the sources link to the campaign is set as a caption.
"""
from __future__ import annotations

import random
import re

from .. import type as T
from ..brief import EditorialBrief
from ..kit import Box, Doc, background, f, pill
from . import scene
from ._editorial import fit_size

#: Words of the headline that are the group's name only when the sources name it.
_GROUP = re.compile(r"\b(?:new|the)?\s*([A-Z][A-Za-z0-9-]{2,})\s+(?:extortion|ransomware|hacking|threat)?\s*"
                    r"(?:gang|group|crew|actors?)\b")


def _group(brief: EditorialBrief) -> str:
    """The group the headline names (e.g. 'Inception'), if it is also an extracted entity."""
    m = _GROUP.search(brief.headline or "")
    if not m:
        return ""
    name = m.group(1)
    return name if name in brief.entities or name.lower() in (brief.text or "") else ""


def alt_for(brief: EditorialBrief) -> tuple[str, str]:
    group = _group(brief)
    en = "Illustration: a voice-phishing phone call aimed at a single sign-on (SSO) login linked to several work apps"
    ua = ("Ілюстрація: голосовий фішинг — телефонний дзвінок, спрямований на обліковий запис у системі єдиного "
          "входу (SSO), до якого під'єднано кілька робочих застосунків")
    if group:
        en += f"; the caption names the group '{group}'"
        ua += f"; у підписі — назва угруповання «{group}»"
    return en + ".", ua + "."


def _phone(doc: Doc, x: float, y: float, accent: str, danger: str, safe: str) -> None:
    w, h = 250.0, 470.0
    doc.rect(x + 14, y + 26, w, h, "#000", 40, opacity=0.35, extra=f' filter="{doc.blur(18)}"')
    doc.rect(x, y, w, h, "#0B0F1A", 40, stroke="#3A4256", sw=4)
    doc.rect(x + 14, y + 14, w - 28, h - 28, "#141B2B", 30)
    # an unnamed caller: a blank avatar, no number, no name
    doc.circle(x + w / 2, y + 150, 52, "#2A3348")
    doc.circle(x + w / 2, y + 136, 20, "#4A5570")
    doc.path(f"M{f(x + w / 2 - 34)} {f(y + 186)}q34 -44 68 0", stroke="#4A5570", sw=14)
    doc.rect(x + 62, y + 226, w - 124, 14, "#2A3348", 7)
    doc.rect(x + 82, y + 252, w - 164, 12, "#2A3348", 6)
    # answer / decline
    doc.circle(x + 72, y + 390, 30, safe)
    doc.circle(x + w - 72, y + 390, 30, danger)
    for cx in (x + 72, x + w - 72):
        doc.path(f"M{f(cx - 13)} {f(y + 384)}q13 -12 26 0", stroke="#FFFFFF", sw=6)
    # the voice leaving the phone
    for k in range(3):
        r = 60 + k * 46
        doc.path(f"M{f(x + w + 20)} {f(y + 150 - r * 0.6)}A{f(r)} {f(r)} 0 0 1 {f(x + w + 20)} {f(y + 150 + r * 0.6)}",
                 stroke=accent, sw=8, opacity=0.9 - k * 0.22)


def _sso_card(doc: Doc, x: float, y: float) -> None:
    pal = doc.pal
    w, h = 430.0, 420.0
    doc.rect(x + 16, y + 26, w, h, "#000", 24, opacity=0.35, extra=f' filter="{doc.blur(18)}"')
    doc.rect(x, y, w, h, pal.surface, 24, stroke=pal.line, sw=3)
    size = 64.0
    doc.text("SSO", x + 48, y + 50 + T.cap_height(size, "display"), size, pal.on_surface, "display")
    doc.rect(x + 48, y + 150, w - 96, 64, pal.surface2, 12, stroke=pal.line, sw=2)
    doc.rect(x + 74, y + 176, 180, 12, pal.muted, 6)
    # the password: what the call is after
    doc.rect(x + 48, y + 236, w - 96, 64, pal.surface2, 12, stroke=pal.danger, sw=5)
    for k in range(8):
        doc.circle(x + 84 + k * 36, y + 268, 10, pal.danger)
    doc.rect(x + 48, y + 330, w - 96, 52, pal.accent, 12)


def _app(doc: Doc, x: float, y: float, kind: int) -> None:
    pal = doc.pal
    s = 104.0
    doc.rect(x, y, s, s, pal.surface, 22, stroke=pal.line, sw=3)
    c = pal.muted
    if kind == 0:      # mail
        doc.rect(x + 24, y + 32, 56, 40, "none", 6, stroke=c, sw=5)
        doc.path(f"M{f(x + 24)} {f(y + 34)}L{f(x + 52)} {f(y + 56)}L{f(x + 80)} {f(y + 34)}", stroke=c, sw=5)
    elif kind == 1:    # chat
        doc.rect(x + 24, y + 28, 56, 40, "none", 10, stroke=c, sw=5)
        doc.path(f"M{f(x + 36)} {f(y + 68)}l-6 14l18 -14", stroke=c, sw=5)
    elif kind == 2:    # files
        doc.path(f"M{f(x + 30)} {f(y + 24)}h30l16 16v40h-46z", stroke=c, sw=5)
        doc.line((x + 40, y + 56), (x + 66, y + 56), c, 5)
    elif kind == 3:    # calendar
        doc.rect(x + 26, y + 30, 52, 46, "none", 6, stroke=c, sw=5)
        doc.line((x + 26, y + 44), (x + 78, y + 44), c, 5)
    else:              # grid of records
        for i in range(2):
            for j in range(2):
                doc.rect(x + 28 + i * 26, y + 28 + j * 26, 20, 20, c, 4)


@scene("vishing_sso")
def vishing_sso(doc: Doc, brief: EditorialBrief, rng: random.Random) -> None:
    p = doc.pal
    background(doc, light=(0.45, 0.2))
    group = _group(brief)
    kicker = doc.t("VOICE PHISHING")
    doc.text(kicker, 150, 150, 30, p.accent, "ui_bold", tracking=4)
    if group:
        size = fit_size(group, 64, 520, "display")
        doc.text(group, 148, 150 + 18 + T.cap_height(size, "display"), size, p.ink, "display")
    _phone(doc, 150, 300, p.accent, p.danger, p.safe)
    # the call's path to the sign-in
    # the call's path from the phone's voice to the password field it is after
    doc.path("M560 450C680 450 740 568 856 568", stroke=p.danger, sw=6, dash="18 14")
    doc.poly([(856, 553), (886, 568), (856, 583)], p.danger)
    cx, cy = 890.0, 300.0
    _sso_card(doc, cx, cy)
    # the apps that sign-in is linked to: neutral, only linked
    apps_x = 1420.0
    ys = [210.0, 340.0, 470.0, 600.0]
    for k, ay in enumerate(ys):
        doc.path(f"M{f(cx + 430)} {f(cy + 210)}C{f(cx + 480)} {f(cy + 210)} {f(apps_x - 60)} {f(ay + 52)} "
                 f"{f(apps_x)} {f(ay + 52)}", stroke=p.line, sw=4, dash="4 10")
        _app(doc, apps_x, ay, k)
    pill(doc, cx, cy + 470, doc.t("SINGLE SIGN-ON"), fg=p.on_surface, bg=p.surface2, size=22, font="ui_bold", pad=14)
    doc.focus = Box(110, 100, 1430, 805)
    _ = rng
