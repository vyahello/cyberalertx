"""Domain models for the AI content layer.

`ThreatPost` is the structured output the generator produces — what an UI,
notifier, or downstream feed renders. It is intentionally decoupled from
the data-layer `NewsItem`: a single NewsItem can produce multiple
ThreatPosts (different languages, different audiences) without polluting
the ingestion schema.

`ThreatPostResponse` is the Pydantic shape we hand to the Claude SDK for
`messages.parse()`. Keeping it separate from `ThreatPost` lets us:
  - evolve the public output schema without forcing model-prompt changes
  - swap in different schemas per provider if their constraint coverage differs
  - validate inbound LLM output before constructing the public dataclass
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


ThreatLevel = Literal["Low", "Medium", "High", "Critical"]

# Reference types we recognize. Frontend renders an icon per type.
ReferenceType = Literal["cve", "advisory", "vendor", "cert", "news"]


@dataclass
class Reference:
    """One external reference attached to a ThreatPost.

    Examples:
      * {"type": "cve",      "label": "CVE-2026-1234", "url": "https://nvd.nist.gov/.../CVE-2026-1234"}
      * {"type": "advisory", "label": "CISA AA26-...",  "url": "https://www.cisa.gov/..."}
      * {"type": "vendor",   "label": "Microsoft MSRC", "url": "https://msrc.microsoft.com/..."}
    """
    type: str
    label: str
    url: str

    def to_dict(self) -> Dict[str, Any]:
        return {"type": self.type, "label": self.label, "url": self.url}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Reference":
        return cls(
            type=str(data.get("type", "news")),
            label=str(data.get("label", "")),
            url=str(data.get("url", "")),
        )


class ReferenceResponse(BaseModel):
    """Pydantic mirror of `Reference` for LLM structured output."""
    type: ReferenceType = "news"
    label: str
    url: str


@dataclass
class ThreatPost:
    """Structured, human-friendly threat post (output of the AI layer).

    Two layers of body content:
      * `short_summary` — the FEED text. One tight paragraph, 100-200
        chars, scanning-friendly. The card displays this.
      * `detail_body` — the DETAIL PAGE text. 2-5 short paragraphs
        separated by `\\n\\n`, expanding on what happened, who's
        affected, attack flow, signs of compromise. Detail page
        renders this. Empty for items where no expanded analysis
        was generated (rule-based or older cached posts).

    `references` lists external pointers (CVE, advisory, vendor blog).
    Frontend shows them as a compact list on the detail page only —
    never on cards."""

    title: str
    short_summary: str
    threat_level: str  # one of ThreatLevel
    why_it_matters: str
    affected_users: List[str]
    what_to_do: List[str]
    what_not_to_do: List[str] = field(default_factory=list)
    quick_facts: List[str] = field(default_factory=list)
    emotional_weight: float = 0.0
    reading_time_seconds: int = 25
    # Plain-language one-liner — "what this means for you" in everyday words,
    # no jargon, written for a non-technical reader. Leads the feed card, the
    # detail page, and the Telegram post. Optional + defaulted so older cached
    # posts (which predate it) load cleanly and consumers fall back to
    # `short_summary` when it's empty.
    plain_summary: str = ""
    # ----- new in v0.4 (additive — defaults preserve cache compat) -----
    detail_body: str = ""
    references: List[Reference] = field(default_factory=list)
    # ----- new in v0.5: the three questions a non-expert opens a post to
    # answer. Previously the reader learned that a flaw exists and that
    # "Linux server administrators" are affected, but never how to check
    # their own machine, what to do if they'd already been hit, or why the
    # severity badge says what it says. All defaulted, so every cached post
    # written before these existed still loads.
    #
    # `am_i_affected` — 2-3 self-checks the reader runs themselves.
    am_i_affected: List[str] = field(default_factory=list)
    # `if_already_affected` — recovery steps for "I already clicked it".
    if_already_affected: List[str] = field(default_factory=list)
    # `severity_reason` — one plain sentence explaining the threat level.
    severity_reason: str = ""
    # Provenance — handy for debugging, telemetry, and cache invalidation.
    language: str = "en"
    source_fingerprint: str = ""
    generated_by: str = "rule_based"
    # ----- new in v0.6: editorial review state. All defaulted, so every post
    # cached before review existed loads as `auto` (published, never queued).
    #
    # `review_status` — "auto" (published without review), "pending" (the
    #   scorecard asked for a human look), "approved" / "rejected" (a human
    #   decided). What each status means for publishing is decided by
    #   `CYBERALERTX_REVIEW_MODE`; see `ai/review.py`.
    # `quality` — the scorecard summary and fact-check findings recorded
    #   when the post was generated. An internal indicator, not a measure of
    #   truth; see `ai/scorecard.py`.
    # `reviewed_by` / `reviewed_at` — who decided, and when (ISO-8601 UTC).
    review_status: str = "auto"
    quality: Dict[str, Any] = field(default_factory=dict)
    reviewed_by: str = ""
    reviewed_at: str = ""
    # ----- new in v0.7: when this AI text was written (ISO-8601 UTC, set by
    # the generator when it caches the render). The sitemap's lastmod for the
    # edition's URL. Empty on posts cached before it existed: their lastmod
    # stays the story's publication time.
    rendered_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ThreatPost":
        return cls(
            title=data["title"],
            short_summary=data["short_summary"],
            threat_level=data["threat_level"],
            why_it_matters=data["why_it_matters"],
            affected_users=list(data.get("affected_users", [])),
            what_to_do=list(data.get("what_to_do", [])),
            what_not_to_do=list(data.get("what_not_to_do", [])),
            quick_facts=list(data.get("quick_facts", [])),
            emotional_weight=float(data.get("emotional_weight", 0.0)),
            reading_time_seconds=int(data.get("reading_time_seconds", 25)),
            plain_summary=str(data.get("plain_summary", "")),
            detail_body=str(data.get("detail_body", "")),
            am_i_affected=list(data.get("am_i_affected", [])),
            if_already_affected=list(data.get("if_already_affected", [])),
            severity_reason=str(data.get("severity_reason", "")),
            references=[
                Reference.from_dict(r) if isinstance(r, dict) else r
                for r in (data.get("references") or [])
            ],
            language=data.get("language", "en"),
            source_fingerprint=data.get("source_fingerprint", ""),
            generated_by=data.get("generated_by", "rule_based"),
            review_status=_review_status(data.get("review_status")),
            quality=dict(data["quality"]) if isinstance(data.get("quality"), dict) else {},
            reviewed_by=str(data.get("reviewed_by") or ""),
            reviewed_at=str(data.get("reviewed_at") or ""),
            rendered_at=str(data.get("rendered_at") or ""),
        )


#: Every value `ThreatPost.review_status` may hold. Anything else on disk
#: (a typo in a hand edit, a future status this build doesn't know) loads as
#: "auto" rather than failing the whole post.
REVIEW_STATUSES: tuple[str, ...] = ("auto", "pending", "approved", "rejected")


def _review_status(value: object) -> str:
    return value if isinstance(value, str) and value in REVIEW_STATUSES else "auto"


class ThreatPostResponse(BaseModel):
    """Schema we ask the LLM to produce via structured outputs.

    Field order matches the spec for prompt-cache friendliness.
    Constraints (min/max length, ge/le) are intentionally minimal — the
    Anthropic SDK strips unsupported constraints; we re-validate ourselves
    in `ContentGenerator._post_from_response()`.

    `detail_body` and `references` are optional (default empty) — the
    generator works without them on older prompts and the validator
    treats their absence as "nothing extra to show".
    """

    title: str
    short_summary: str
    # Everyday-language one-liner for non-technical readers (optional so older
    # prompts / cached responses still validate). See `ThreatPost.plain_summary`.
    plain_summary: str = ""
    threat_level: ThreatLevel
    why_it_matters: str
    affected_users: List[str]
    what_to_do: List[str]
    what_not_to_do: List[str]
    quick_facts: List[str]
    emotional_weight: float
    reading_time_seconds: int
    detail_body: str = ""
    references: List[ReferenceResponse] = Field(default_factory=list)
    # Reader-1 fields (see the two-reader framing in templates.py). Optional
    # so a response from an older prompt still validates instead of failing
    # the whole render.
    am_i_affected: List[str] = Field(default_factory=list)
    if_already_affected: List[str] = Field(default_factory=list)
    severity_reason: str = ""


__all__ = [
    "REVIEW_STATUSES",
    "ThreatPost",
    "ThreatPostResponse",
    "ThreatLevel",
    "Reference",
    "ReferenceResponse",
    "ReferenceType",
]
