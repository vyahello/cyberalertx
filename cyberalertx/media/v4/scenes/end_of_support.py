"""End of support / end of life: a product that no longer receives fixes.

An advisory that a product line has reached end of support is not an attack
and not a vulnerability report of its own: nothing is drawn as exploited. The
picture is the device itself, greyed out, with its support stamped as ended.
Every label is the story's own: the product the headline names, the model or
generation it names ("Gen 6"), the device type ("firewalls"), and the
consequences the sources state ("no security patches", "retire and replace").
"""
from __future__ import annotations

import random
import re

from .. import type as T
from ..brief import EditorialBrief
from ..kit import H, W, Box, Doc, pill
from . import scene
from ._editorial import fit_size, grid, primary_product, stamp
from ._objects import appliance, server

_MODEL = re.compile(r"\b(Gen(?:eration)?\s*\d+|v\d+(?:\.\d+)*|\d+(?:\.\d+)+|\d+\.x|Series\s+\w+)\b", re.I)
_DEVICE = re.compile(r"\b(firewalls?|routers?|switches|switch|appliances?|gateways?|servers?|devices?|NAS|"
                     r"access points?|controllers?)\b", re.I)
_NO_PATCHES = re.compile(r"won.t (?:get|receive) (?:any )?(?:more )?(?:security )?(?:patches|updates|fixes)|"
                         r"no (?:more|further|longer) (?:security )?(?:patches|updates|fixes)|"
                         r"no longer (?:receive|get) (?:security )?(?:patches|updates|fixes)", re.I)
_REPLACE = re.compile(r"\b(?:retire|replace|migrat\w* to|upgrade to)\b", re.I)


def _labels(brief: EditorialBrief) -> tuple[str, str, str, list[str]]:
    """(product, model, device, stated consequences)."""
    head = brief.headline or ""
    name, _ = primary_product(brief)
    model_m = _MODEL.search(head)
    model = re.sub(r"\s+", " ", model_m.group(1)) if model_m else ""
    dev_m = _DEVICE.search(head)
    device = dev_m.group(1).lower() if dev_m else ""
    stated = []
    if _NO_PATCHES.search(head) or _NO_PATCHES.search(brief.text or ""):
        stated.append("no security patches")
    if _REPLACE.search(brief.text or ""):
        stated.append("retire and replace")
    return name, model, device, stated


def alt_for(brief: EditorialBrief) -> tuple[str, str]:
    name, model, device, stated = _labels(brief)
    sub = " ".join(x for x in (model, device) if x)
    en = "Illustration: a retired device" + (f" labelled '{name}'" if name else "")
    ua = "Ілюстрація: виведений з обігу пристрій" + (f" з позначкою «{name}»" if name else "")
    if sub:
        en += f" ('{sub}')"
        ua += f" («{sub}»)"
    en += ", stamped 'END OF SUPPORT'"
    ua += ", зі штампом «END OF SUPPORT»"
    if stated:
        en += ", tagged " + " and ".join(f"'{x}'" for x in stated)
        ua += ", з позначками " + " і ".join(f"«{x}»" for x in stated)
    return en + ".", ua + "."


@scene("end_of_support")
def end_of_support(doc: Doc, brief: EditorialBrief, rng: random.Random) -> None:
    p = doc.pal
    name, model, device, stated = _labels(brief)
    doc.rect(0, 0, W, H, doc.lin([(0, "#1E242B", 1), (1, "#0B0E12", 1)], 0, 0, 0.35, 1))
    grid(doc, 80, 0.08)
    keep: list[Box] = []
    # the product line: greyed out, the way hardware looks once it is retired
    with doc.g(opacity=0.62):
        if device.startswith("server"):
            server(doc, 1020, 600, 740, "#6B7280", rng)
        else:
            appliance(doc, 1030, 640, 880, "#6B7280", rng)
    stamp(doc, 990, 470, "END OF SUPPORT", p.warn, 66, -7)
    keep.append(Box(610, 380, 760, 170))
    # the product's name and model, as the headline gives them
    title = name or "End of support"
    size = fit_size(title, 132, 920)
    base = 110 + T.cap_height(size, "display")
    doc.text(title, 90, base, size, p.ink, "display", tracking=-size * 0.015)
    keep.append(Box(90, base - T.cap_height(size, "display"), T.measure(title, size, "display"), size))
    y = base + 66
    sub = " ".join(x for x in (model, device) if x)
    if sub:
        doc.text(sub, 94, y, 52, p.muted, "ui")
        keep.append(Box(94, y - 44, T.measure(sub, 52, "ui"), 56))
        y += 80
    for label in stated:
        b = pill(doc, 94, y, label, fg="#0B0E12", bg=p.warn, size=40, font="ui_bold", pad=16)
        keep.append(b)
        y = b.b + 22
    x0 = min(b.x for b in keep) - 40
    y0 = min(b.y for b in keep) - 40
    x1 = max(b.r for b in keep) + 40
    y1 = max(b.b for b in keep) + 40
    w = max(1100.0, x1 - x0, (y1 - y0) * 16 / 9)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    doc.focus = Box(cx - w / 2, cy - w * 9 / 32, w, w * 9 / 16)
