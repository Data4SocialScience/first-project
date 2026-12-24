"""Owner-supplied stock media is tried before Pixabay (stubbed, no network)."""

from __future__ import annotations

import hashlib
import json
import struct
import zlib
from pathlib import Path
from types import SimpleNamespace

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
from vp.providers import openverse, pixabay


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "owner_media_test"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.media_types: dict[str, str] = {}
        self.extra = {"run_id": "owner_media_test"}

    def write_artifact(self, data, media_type="application/json", **kwargs):
        aid = f"art_{len(self.data)}"
        self.data[aid] = data
        self.media_types[aid] = media_type
        return ArtifactRef(
            artifact_id=aid,
            tenant_id=self.tenant_id,
            object_key=aid,
            sha256="0" * 64,
            media_type=media_type,
        )


def _png(path: Path, width: int = 8, height: int = 8) -> None:
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _scene(scene_id: str = "scene_1", *, ranked: bool = False) -> dict[str, object]:
    scene: dict[str, object] = {
        "scene_id": scene_id,
        "main_subject": "computer screen",
        "sentence": "The dashboard shows the product screen.",
        "visual_query": "computer screen",
        "visual_queries": ["computer screen", "product dashboard screen"],
    }
    if not ranked:
        scene["context"] = "desk"
        scene["shot_size"] = "wide"
    return scene


def _install_http_stub(monkeypatch) -> list[str]:
    # Pixabay HTTP is stubbed below; the adapter still resolves its key first, so a
    # clean machine with no PIXABAY_API_KEY needs a placeholder.
    monkeypatch.setenv("PIXABAY_API_KEY", "test_pixabay_key")
    calls: list[str] = []

    class Client:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def request_json(self, method, url, **kwargs):
            calls.append(url)
            return {"hits": []}, SimpleNamespace(provider_request_id="stub")

        def request(self, method, url, **kwargs):
            calls.append(url)
            return SimpleNamespace(status=200, body=b"")

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    monkeypatch.setattr(openverse, "find_openverse_candidate", lambda *a, **k: None)
    return calls


def _install_vision(monkeypatch, content: str) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []

    def fake(ctx, *, prompt, images, idempotency_key):
        calls.append({"prompt": prompt, "images": list(images), "key": idempotency_key})
        return 200, content

    monkeypatch.setattr(pixabay, "stock_vision_text", fake)
    return calls


def _request(ctx: MemoryContext, media: Path, scenes: tuple[dict[str, object], ...]):
    return StockSearchRequest(
        tenant_id=ctx.tenant_id,
        job_id=ctx.job_id,
        queries=("computer screen",),
        aspect_ratio="16:9",
        scenes=scenes,
        owner_media_dir=str(media),
    )


def test_owner_screenshot_matches_scene_without_pixabay(monkeypatch, tmp_path: Path) -> None:
    media = tmp_path / "media"
    media.mkdir()
    image = media / "dashboard.png"
    _png(image)
    before = hashlib.sha256(image.read_bytes()).hexdigest()
    calls = _install_http_stub(monkeypatch)
    vision = _install_vision(
        monkeypatch,
        json.dumps({"score": 9, "obviously_else": False, "shot_size": "wide"}),
    )
    ctx = MemoryContext()
    result = pixabay.PixabayStock(ctx).execute(_request(ctx, media, (_scene(),)))
    chosen = result["candidates"][0]
    assert chosen.provider == "owner"
    assert chosen.licence_type == "owner-supplied"
    assert chosen.attribution_required is False
    assert chosen.media_kind == "photo"
    assert chosen.grade == "good"
    assert chosen.visual_score == 9
    assert ctx.data[chosen.clip.artifact_id] == image.read_bytes()
    assert calls == []
    assert len(vision) == 1 and len(vision[0]["images"]) == 1
    assert hashlib.sha256(image.read_bytes()).hexdigest() == before
    assert image.is_file()


def test_owner_file_is_used_at_most_once(monkeypatch, tmp_path: Path) -> None:
    media = tmp_path / "media"
    media.mkdir()
    _png(media / "dashboard.png")
    calls = _install_http_stub(monkeypatch)
    vision = _install_vision(
        monkeypatch,
        json.dumps({"score": 9, "obviously_else": False, "shot_size": "wide"}),
    )
    ctx = MemoryContext()
    result = pixabay.PixabayStock(ctx).execute(
        _request(ctx, media, (_scene("scene_1"), _scene("scene_2")))
    )
    candidates = list(result["candidates"])
    assert [candidate.provider for candidate in candidates] == ["owner", "local_card"]
    assert candidates[0].provider_clip_id == "dashboard.png"
    assert candidates[1].scene_id == "scene_2"
    assert len(vision) == 1
    assert calls != []


def test_low_owner_score_falls_through_to_pixabay(monkeypatch, tmp_path: Path) -> None:
    media = tmp_path / "media"
    media.mkdir()
    _png(media / "dashboard.png")
    calls = _install_http_stub(monkeypatch)
    vision = _install_vision(
        monkeypatch,
        json.dumps({"score": 2, "obviously_else": False, "shot_size": "wide"}),
    )
    ctx = MemoryContext()
    result = pixabay.PixabayStock(ctx).execute(_request(ctx, media, (_scene(),)))
    assert result["candidates"][0].provider == "local_card"
    assert len(vision) == 1
    assert any("/api/" in call or "pixabay" in call for call in calls)


def test_owner_media_is_used_in_ranked_scenes_without_pixabay(
    monkeypatch, tmp_path: Path
) -> None:
    media = tmp_path / "media"
    media.mkdir()
    _png(media / "dashboard.png")
    calls = _install_http_stub(monkeypatch)
    _install_vision(
        monkeypatch,
        json.dumps({"reviews": [{"id": "dashboard.png", "score": 8, "obviously_else": False}]}),
    )
    ctx = MemoryContext()
    result = pixabay.PixabayStock(ctx).execute(
        _request(ctx, media, (_scene("scene_ranked", ranked=True),))
    )
    chosen = result["candidates"][0]
    assert (chosen.provider, chosen.media_kind, chosen.grade) == ("owner", "photo", "good")
    assert calls == []


def test_motionless_owner_video_is_skipped_not_used_as_still(
    monkeypatch, tmp_path: Path
) -> None:
    media = tmp_path / "media"
    media.mkdir()
    (media / "clip.mp4").write_bytes(b"not-a-real-video")
    monkeypatch.setattr(pixabay, "_owner_media_thumbnail", lambda path: b"jpeg-thumb")
    monkeypatch.setattr(pixabay, "stock_video_has_motion", lambda data: False)
    calls = _install_http_stub(monkeypatch)
    _install_vision(
        monkeypatch,
        json.dumps({"score": 9, "obviously_else": False, "shot_size": "wide"}),
    )
    ctx = MemoryContext()
    result = pixabay.PixabayStock(ctx).execute(_request(ctx, media, (_scene(),)))
    assert result["candidates"][0].provider == "local_card"
    assert calls != []


def test_a_broken_owner_review_falls_back_to_stock_instead_of_stopping(monkeypatch) -> None:
    from types import SimpleNamespace

    import pytest

    from vp.failures import FailureType, PipelineFailure
    from vp.providers import pixabay

    stock = pixabay.PixabayStock.__new__(pixabay.PixabayStock)

    def bad_review(*args, **kwargs):
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Owner media review returned invalid scores")

    monkeypatch.setattr(stock, "_owner_media_review", bad_review)
    assert stock._owner_media_candidate(SimpleNamespace(), None, {"scene_id": "s1"}, set()) is None

    def cap(*args, **kwargs):
        raise PipelineFailure(FailureType.BUDGET_BLOCKED, "cap reached")

    monkeypatch.setattr(stock, "_owner_media_review", cap)
    with pytest.raises(PipelineFailure):
        stock._owner_media_candidate(SimpleNamespace(), None, {"scene_id": "s1"}, set())
