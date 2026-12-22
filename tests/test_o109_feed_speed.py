"""O109: finding an article's illustration must not rebuild the whole media store.

From 20 Dec 2026 the 120-post feed took longer than the website's 5 s timeout,
because each post built every media record twice, and the home page froze.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from cyberalertx.media.assets import MediaAsset, MediaStore


def _asset(n: int, *members: str, **kw: Any) -> MediaAsset:
    base: dict[str, Any] = {"asset_id": f"illus:{n}", "story_key": f"s:{n}", "asset_type": "editorial_illustration",
                            "status": "validated", "members": list(members), "generation_model": "cax-editorial-4"}
    return MediaAsset(**{**base, **kw})


def test_a_lookup_builds_only_the_matching_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = MediaStore(tmp_path)
    store.put_many(_asset(n, f"fp{n}") for n in range(500))
    built = []
    real = MediaAsset.from_dict.__func__                                 # type: ignore[attr-defined]
    monkeypatch.setattr(MediaAsset, "from_dict", classmethod(lambda cls, d: built.append(1) or real(cls, d)))
    for n in range(100):
        got = store.illustration_for_member(f"fp{n}")
        assert got is not None and got.asset_id == f"illus:{n}"
    assert len(built) == 100
    assert store.illustration_for_member("unknown") is None


def test_unusable_records_never_match(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    store.put_many([_asset(1, "a", status="failed"), _asset(2, "a", status="superseded"),
                    _asset(3, "a", asset_type="branded_card")])
    assert store.illustration_for_member("a") is None


def test_changes_are_seen_at_once_including_from_another_process(tmp_path: Path) -> None:
    reader, writer = MediaStore(tmp_path), MediaStore(tmp_path)
    assert reader.illustration_for_member("a") is None
    writer.put(_asset(1, "a", "b"))
    assert reader.illustration_for_member("a") is not None
    writer.put(_asset(1, "b"))                                           # released from the story
    assert reader.illustration_for_member("a") is None and reader.illustration_for_member("b") is not None
    reader.put(_asset(2, "a"))                                           # its own write
    got = reader.illustration_for_member("a")
    assert got is not None and got.asset_id == "illus:2"
