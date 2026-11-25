"""The fixed labels V4 images draw and quote in their alt text.

A cover's heading ('EXPLOITATION', 'REPORT'), its status tag ('COMPROMISE
CONFIRMED', 'UNDER INVESTIGATION'), an advisory's status ('SUSPECTED
EXPLOITATION', 'END OF SUPPORT'), a case file's group ('SUSPECTS'): words the
renderer chooses from these tables, never names taken from a source. The
Threads image gate (`threads.editorial.image_problems`) removes exactly these
quoted labels before it looks for names the source does not give; a quoted
name, a number or a label combined with anything else is still checked.

Built from the scenes' own tables so the two cannot drift apart; the few
labels written inline in a scene are listed here and guarded by a test that
scans every scene for quoted capitals.
"""
from __future__ import annotations

import re

from .scenes import dossier, police_takedown, vuln_advisory

#: Labels written inline in a scene's alt text (kept in step by tests/test_threads_alt_labels.py).
_INLINE = {"END OF SUPPORT", "OFFLINE", "BREACH", "STOLEN", "EXPLOITED", "ADVISORY",
           "TROJANIZED", "MALICIOUS VERSION", "REPORTED"}


def _collect() -> frozenset[str]:
    out: set[str] = set(_INLINE)
    for look in dossier._LOOKS.values():
        out.add(look.word)                                   # the heading
        if look.word not in ("REPORT", "ANALYSIS"):
            out.add(look.word.capitalize())                  # the lead when nothing is named ("Briefing" otherwise)
    out |= set(dossier._STATUS.values()) | {"ANALYSIS", "UNDER INVESTIGATION", "UNVERIFIED CLAIM", "Briefing"}
    out |= set(vuln_advisory._ON_PAPER) | {"CRITICAL", "HIGH"}
    out |= {label for _, label in police_takedown._GROUPS} | {"SUSPECTS"}
    out |= {word for _, word in police_takedown._ACTIONS}
    return frozenset(out)


ALT_LABELS: frozenset[str] = _collect()
_QUOTED = re.compile("'(?:" + "|".join(re.escape(w) for w in sorted(ALT_LABELS, key=len, reverse=True)) + ")'")


def without_labels(alt: str) -> str:
    """The EN alt text with every quoted renderer label removed (the quotes stay)."""
    return _QUOTED.sub("''", alt)


__all__ = ["ALT_LABELS", "without_labels"]
