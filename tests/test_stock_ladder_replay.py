"""End-to-end offline replay of the stock fallback ladder across four scenes."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
from vp.providers import openverse, pexels, pixabay

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "stock_ladder"


class MemoryContext:
    tenant_id = "tenant_default"
    job_id = "stock_ladder_replay"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.extra = {"run_id": self.job_id}

    def write_artifact(self, data, media_type="application/json", **kwargs):
        artifact_id = f"art_{len(self.data)}"
        self.data[artifact_id] = data
        return ArtifactRef(
            artifact_id=artifact_id,
            tenant_id=self.tenant_id,
            object_key=artifact_id,
            sha256="0" * 64,
            media_type=media_type,
        )


def _load_fixtures() -> tuple[list[dict[str, object]], dict[str, object]]:
    scenes = json.loads((FIXTURE_DIR / "scenes.json").read_text())
    hits = json.loads((FIXTURE_DIR / "stock_hits.json").read_text())
    return scenes, hits


def test_stock_ladder_replay_end_to_end(monkeypatch) -> None:
    scenes, fixtures = _load_fixtures()
    pixabay_photos = fixtures["pixabay_photos"]
    pexels_videos = fixtures["pexels_videos"]
    grounding_subjects = fixtures["grounding_subjects"]
    calls: list[dict[str, object]] = []
    vision_calls: list[dict[str, object]] = []
    grounding_calls: list[dict[str, object]] = []
    openverse_calls: list[str] = []

    assert len(scenes) == 4
    assert all(len(scene["alternates"]) >= 3 for scene in scenes)

    class Client:
        def __init__(self, *args, **kwargs) -> None:
            self.args = args
            self.kwargs = kwargs

        def request_json(self, method: str, url: str, **kwargs):
            calls.append({"method": method, "url": url, "kwargs": kwargs})
            parsed = urlsplit(url)
            params = parse_qs(parsed.query)
            if parsed.hostname == "api.pexels.com":
                query = (params.get("query") or [""])[0]
                if parsed.path.endswith("/videos/search"):
                    videos = pexels_videos.get(query, [])
                    return {"videos": videos}, SimpleNamespace(
                        provider_request_id="stub", headers={}
                    )
                return {"photos": []}, SimpleNamespace(provider_request_id="stub", headers={})
            if "/videos/" in parsed.path:
                hits: list[dict[str, object]] = []
            else:
                query = (params.get("q") or [""])[0]
                hits = list(pixabay_photos.get(query, []))
            return {"hits": hits}, SimpleNamespace(provider_request_id="stub")

        def request(self, method: str, url: str, **kwargs):
            calls.append({"method": method, "url": url, "kwargs": kwargs})
            return SimpleNamespace(status=200, body=b"fake-media-bytes", headers={})

    def fake_vision(ctx, *, prompt, images, idempotency_key):
        if idempotency_key.startswith("stock_ground:"):
            scene_id = idempotency_key.rsplit(":", 1)[-1]
            grounding_calls.append(
                {
                    "scene_id": scene_id,
                    "idempotency_key": idempotency_key,
                    "prompt": prompt,
                    "images": list(images),
                }
            )
            subjects = list(grounding_subjects.get(scene_id, []))
            return 200, json.dumps({"scenes": [{"scene_id": scene_id, "subjects": subjects}]})
        match = re.search(r"Candidate ids in image order: (\[.*?\])\.", prompt, re.S)
        assert match is not None
        ids = json.loads(match.group(1))
        vision_calls.append(
            {
                "idempotency_key": idempotency_key,
                "ids": list(ids),
                "prompt": prompt,
            }
        )
        return 200, json.dumps(
            {
                "reviews": [
                    {
                        "id": clip_id,
                        "score": 9,
                        "setting_ok": True,
                        "obviously_else": False,
                        "shot_size": "wide",
                    }
                    for clip_id in ids
                ]
            }
        )

    def fake_openverse(request, ctx, scene, **kwargs):
        openverse_calls.append(scene["scene_id"])
        return None

    monkeypatch.setenv("PEXELS_API_KEY", "offline-pexels-key")
    monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "offline-pixabay-key")
    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pexels, "ProviderHTTPClient", Client)
    monkeypatch.setattr(pixabay, "_check_rate_limit", lambda: None)
    monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
    monkeypatch.setattr(pixabay, "stock_vision_text", fake_vision)
    monkeypatch.setattr(pixabay, "stock_video_has_motion", lambda data: True)
    monkeypatch.setattr(openverse, "find_openverse_candidate", fake_openverse)

    ctx = MemoryContext()
    result = pixabay.PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            queries=("table lamp",),
            aspect_ratio="16:9",
            scenes=tuple(scenes),
        )
    )

    by_scene = {candidate.scene_id: candidate for candidate in result["candidates"]}
    assert set(by_scene) == {scene["scene_id"] for scene in scenes}

    # Scene A: the main subject matches immediate Pixabay hits.
    scene_a = by_scene["scene_a"]
    assert scene_a.provider == "pixabay"
    assert scene_a.subject == "table lamp"
    assert scene_a.grounded_from == ""
    assert scene_a.provider_clip_id in {"1001", "1002"}

    # Scene B: the main subject misses; the second alternate matches, and the
    # pooled Pexels hit wins with Pexels licence metadata.
    scene_b = by_scene["scene_b"]
    assert scene_b.subject == "ceramic vase"
    assert scene_b.grounded_from == "wooden cabinet"
    assert scene_b.provider == "pexels"
    assert scene_b.licence_type == "Pexels License"
    assert scene_b.provider_clip_id is not None
    assert scene_b.provider_clip_id.startswith("pexels:")

    # Scene C: all planned subjects miss, so one grounding call picks a subject
    # built from the tags real probe clips carry.
    scene_c = by_scene["scene_c"]
    assert scene_c.provider == "pixabay"
    assert scene_c.subject == "notebook desk"
    assert scene_c.grounded_from == "window curtain"
    assert scene_c.provider_clip_id == "3001"
    scene_c_grounding = [c for c in grounding_calls if c["scene_id"] == "scene_c"]
    assert len(scene_c_grounding) == 1

    # Scene D: grounding returns an invalid subject, Openverse has nothing, and
    # the scene falls through to a local title card.
    scene_d = by_scene["scene_d"]
    assert scene_d.provider == "local_card"
    assert scene_d.media_kind == "card"
    assert scene_d.grounded_from == ""
    assert openverse_calls == ["scene_d"]

    clip_ids = [
        candidate.provider_clip_id
        for candidate in result["candidates"]
        if candidate.provider_clip_id is not None
    ]
    assert len(clip_ids) == len(set(clip_ids))

    # Paid text calls (vision review plus grounding) stay bounded, and every
    # HTTP call went through the stub transport with zero estimated spend.
    assert len(vision_calls) == 3
    assert len(grounding_calls) == 2
    assert len(vision_calls) + len(grounding_calls) <= 6
    assert all(call["images"] == [] for call in grounding_calls)
    assert calls
    allowed_hosts = {
        "api.pexels.com",
        "cdn.pixabay.com",
        "images.pexels.com",
        "pixabay.com",
        "videos.pexels.com",
    }
    assert all(urlsplit(call["url"]).hostname in allowed_hosts for call in calls)
    assert all((call["kwargs"] or {}).get("estimated_minor") == 0 for call in calls)
