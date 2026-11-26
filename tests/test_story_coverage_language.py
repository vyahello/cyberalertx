"""Story coverage carries each article's language (26 Nov 2026).

The English 1Password page (29838573f890e4f7) listed dev.ua with its Ukrainian
headline under "Also covered by", and the Ukrainian page listed The Hacker
News with its English one. The API now says which language each coverage
article is in; the edition shows headlines only in its own language
(frontend/lib/coverage.ts, e2e tests/e2e/coverage-language.spec.ts).
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from cyberalertx.api.app import build_app
from cyberalertx.models import NewsItem
from tests.test_api import _FakeService, _item

STORY = "s:1password0000"


def _items() -> list[NewsItem]:
    return [
        _item(url_id="bc", source="BleepingComputer", story_key=STORY,
              title="Hijacked GitHub account let attackers siphon 1Password customer data from its servers"),
        _item(url_id="thn", source="The Hacker News", story_key=STORY,
              title="1Password Hacked, Customer Data and Source Code Stolen in GitHub Account Breach"),
        _item(url_id="devua", source="dev.ua", story_key=STORY, language="ua",
              title="Хакер зламав внутрішні системи одного з найбільших менеджерів паролів 1Password"),
        _item(url_id="unk", source="Unknown Feed", story_key=STORY, language="unknown",
              title="Хакери викрали дані клієнтів 1Password"),
        _item(url_id="oth", source="Other Feed", story_key=STORY, language="other",
              title="1Password breach: what we know"),
    ]


def test_every_coverage_entry_says_its_language() -> None:
    items = _items()
    client = TestClient(build_app(service=_FakeService(items)))
    cov = {c["source"]: c for c in client.get(f"/posts/{items[0].fingerprint}").json()["story_coverage"]}
    assert cov["The Hacker News"]["language"] == "en"
    assert cov["dev.ua"]["language"] == "ua"
    assert cov["Unknown Feed"]["language"] == "ua"          # feed gave no language: the headline's script decides
    assert cov["Other Feed"]["language"] == "en"
    assert "BleepingComputer" not in cov                    # the article itself is not its own coverage
