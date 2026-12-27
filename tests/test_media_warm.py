"""New illustrations are drawn in their page sizes before a reader asks (O111)."""
from __future__ import annotations

import httpx
import pytest

from cyberalertx.media import warm as W
from cyberalertx.media.assets import MediaAsset


def asset(sha: str, *, status: str = "validated", kind: str = "editorial_illustration") -> MediaAsset:
    return MediaAsset(asset_id=f"illus:{sha}:{status}:{kind}", story_key="s:1", asset_type=kind, status=status,
                      storage_key=f"{sha * 32}.svg")


def client(codes: list[int], seen: list[str]) -> httpx.Client:
    def answer(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        return httpx.Response(codes.pop(0) if codes else 200)
    return httpx.Client(transport=httpx.MockTransport(answer))


def test_only_served_illustrations_each_once() -> None:
    got = W.media_ids([asset("ab"), asset("ab", status="published"), asset("cd", status="superseded"),
                       asset("ef", kind="branded_card"), asset("12")])
    assert got == ["ab" * 8, "12" * 8]


def test_every_page_size_is_requested_from_the_local_site(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CYBERALERTX_FRONTEND_PROBE_URL", raising=False)
    seen: list[str] = []
    assert W.warm(["a" * 16], client=client([], seen)) == {"ready": 4, "failed": 0}
    assert seen == [f"http://127.0.0.1:3000/media/{'a' * 16}/{s}" for s in W.SIZES]


def test_a_site_that_does_not_answer_is_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CYBERALERTX_FRONTEND_PROBE_URL", "http://127.0.0.1:3000/en")
    seen: list[str] = []
    assert W.warm(["a" * 16, "b" * 16, "c" * 16], client=client([503] * 20, seen)) == {"ready": 0, "failed": 3}
    assert len(seen) == 3
    seen = []
    assert W.warm(["a" * 16], client=client([404, 200, 404, 200], seen)) == {"ready": 2, "failed": 2}


def test_switched_off_with_the_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CYBERALERTX_FRONTEND_PROBE_URL", "off")
    seen: list[str] = []
    assert W.warm(["a" * 16], client=client([], seen)) == {"ready": 0, "failed": 0} and seen == []
