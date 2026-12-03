"""Regressions from the first real preview's failed quality gate."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import httpx
import pytest

from vp.adapters.builtins.edit_adapters import EditPlanCompiler, EditPlanner
from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import EditPlanningRequest, TimelineBuildingRequest
from vp.media.ffmpeg import ffmpeg_bin
from vp.storage import ArtifactStore, FilesystemObjectStore


class _Session:
    def __init__(self) -> None:
        self.objects: dict[tuple[type, str], object] = {}

    def add(self, obj: object) -> None:
        key = getattr(obj, "artifact_id", None) or getattr(obj, "id", None)
        if key is not None:
            self.objects[(type(obj), str(key))] = obj

    def flush(self) -> None:
        pass

    def get(self, model: type, pk: str) -> object | None:
        return self.objects.get((model, pk))


def _make_video(path: Path, *, seconds: int, frozen: bool) -> bytes:
    source = (
        f"color=c=red:s=1280x720:r=5:d={seconds}"
        if frozen
        else f"testsrc2=s=1280x720:r=5:d={seconds}"
    )
    subprocess.run(
        [
            ffmpeg_bin(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            source,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path.read_bytes()


def test_stock_motion_screen_rejects_frozen_ten_second_clip(tmp_path: Path) -> None:
    frozen = _make_video(tmp_path / "frozen.mp4", seconds=10, frozen=True)
    moving = _make_video(tmp_path / "moving.mp4", seconds=20, frozen=False)
    from vp.providers.pixabay import stock_video_has_motion

    assert stock_video_has_motion(frozen) is False
    assert stock_video_has_motion(moving) is True


def test_pixabay_skips_frozen_candidate_and_keeps_moving_clip(tmp_path: Path, monkeypatch) -> None:
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers.pixabay import _SEARCH_CACHE, PixabayStock

    frozen = _make_video(tmp_path / "frozen.mp4", seconds=10, frozen=True)
    moving = _make_video(tmp_path / "moving.mp4", seconds=20, frozen=False)
    monkeypatch.setenv("PIXABAY_API_KEY", "test_key")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approval_dir = tmp_path / "approvals"
    approval_dir.mkdir()
    (approval_dir / "job_stock.json").write_text(
        json.dumps(
            {
                "provider": "pixabay",
                "max_budget_minor": 100,
                "currency": "USD",
                "purpose": "test",
                "approved_by": "owner",
            }
        )
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approval_dir))

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "q=" in url:
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "id": 1,
                            "duration": 10,
                            "tags": "oil, refinery, industry",
                            "videos": {"medium": {"url": "https://cdn.pixabay.com/frozen.mp4"}},
                        },
                        {
                            "id": 2,
                            "duration": 20,
                            "tags": "oil, refinery, industry",
                            "videos": {"medium": {"url": "https://cdn.pixabay.com/moving.mp4"}},
                        },
                    ]
                },
            )
        return httpx.Response(200, content=frozen if "frozen.mp4" in url else moving)

    _SEARCH_CACHE.clear()
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_stock",
        stage="stock",
        store=store,
        profile_hashes={},
        run_id="job_stock",
    )
    from vp.providers.pixabay import FixtureScorer

    ctx = AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id="run_stock",
        extra={
            "run_id": "job_stock",
            "http_transport": httpx.MockTransport(handler),
            "stock_scorer": FixtureScorer({"1": 9.0, "2": 9.0}),
        },
    )
    result = PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id="tenant_test",
            job_id="job_stock",
            queries=("oil refinery",),
            aspect_ratio="16:9",
            max_candidates=1,
        )
    )
    assert len(result["artifacts"]) == 1
    candidates = result.get("candidates") or result.get("extra", {}).get("candidates")
    assert candidates[0].provider_clip_id == "2"


def test_pixabay_curated_ids_skip_unrelated_video_before_download(
    tmp_path: Path, monkeypatch
) -> None:
    from vp.contracts.capabilities import StockSearchRequest
    from vp.providers.pixabay import _SEARCH_CACHE, PixabayStock

    moving = _make_video(tmp_path / "moving.mp4", seconds=20, frozen=False)
    monkeypatch.setenv("PIXABAY_API_KEY", "test_key")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approval_dir = tmp_path / "approvals"
    approval_dir.mkdir()
    (approval_dir / "job_curated.json").write_text(
        json.dumps(
            {
                "provider": "pixabay",
                "max_budget_minor": 100,
                "currency": "USD",
                "purpose": "test",
                "approved_by": "owner",
            }
        )
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approval_dir))
    downloads: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "id=42" in url and "q=" not in url:
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "id": 42,
                            "duration": 20,
                            "tags": "oil, market, trading",
                            "videos": {"medium": {"url": "https://cdn.pixabay.com/market.mp4"}},
                        }
                    ]
                },
            )
        if "q=" in url:
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "id": 17,
                            "duration": 10,
                            "tags": "oil, market, unrelated",
                            "videos": {"medium": {"url": "https://cdn.pixabay.com/unrelated.mp4"}},
                        },
                        {
                            "id": 42,
                            "duration": 20,
                            "tags": "oil, market, trading",
                            "videos": {"medium": {"url": "https://cdn.pixabay.com/market.mp4"}},
                        },
                    ]
                },
            )
        downloads.append(url)
        return httpx.Response(200, content=moving)

    _SEARCH_CACHE.clear()
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_curated",
        stage="stock",
        store=store,
        profile_hashes={},
        run_id="job_curated",
    )
    from vp.providers.pixabay import FixtureScorer

    ctx = AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id="run_curated",
        extra={
            "run_id": "job_curated",
            "http_transport": httpx.MockTransport(handler),
            "stock_scorer": FixtureScorer({"42": 9.0}),
        },
    )
    result = PixabayStock(ctx).execute(
        StockSearchRequest(
            tenant_id="tenant_test",
            job_id="job_curated",
            queries=("oil market",),
            aspect_ratio="16:9",
            max_candidates=2,
            representation_rules={"allowed_pixabay_ids": ["42"]},
        )
    )
    assert len(result["artifacts"]) == 1
    assert len(downloads) == 1
    assert "market.mp4" in downloads[0]


@pytest.mark.parametrize("stock_count,allow_reuse", [(25, False), (15, True)])
def test_edit_plan_covers_long_narration_with_short_stock_shots(
    tmp_path: Path, stock_count: int, allow_reuse: bool
) -> None:
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_edit",
        stage="edit_planning",
        store=store,
        profile_hashes={},
        run_id="job_edit",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_edit")
    shots = {
        "scenes": [
            {
                "scene_id": f"scene_{i}",
                "script_segment_ids": [f"seg_{i}"],
                "visual_source": "stock",
                "visual_query": f"query {i}",
            }
            for i in range(5)
        ]
    }
    shots_art = ctx.write_artifact(
        json.dumps(shots).encode(),
        media_type="application/json",
        adapter_id="test",
        adapter_version="1",
    )
    script_art = ctx.write_artifact(
        b'{"segments": []}',
        media_type="application/json",
        adapter_id="test",
        adapter_version="1",
    )
    result = EditPlanner(ctx).execute(
        EditPlanningRequest(
            tenant_id="tenant_test",
            job_id="job_edit",
            script_ref=ArtifactRef.model_validate(script_art),
            shots_ref=ArtifactRef.model_validate(shots_art),
            style_profile_hash="style_hash",
            params={
                "word_timings": [{"start_s": 0.0, "end_s": 80.56}],
                "total_duration_s": 80.56,
                "pacing": {"min_shot_s": 1.0, "max_shot_s": 4.0},
                "available_stock_clips": [
                    {"artifact_id": f"clip_{i}", "duration_s": 10.0 if i % 2 else 20.0}
                    for i in range(stock_count)
                ],
                "allow_stock_reuse": allow_reuse,
            },
        )
    )
    plan = json.loads(ctx.read_bytes(result["artifacts"][0]["artifact_id"]))
    scenes = plan["scenes"]
    assert len(scenes) >= 23
    assert all(1.0 <= s["target_duration_s"] <= 4.0 for s in scenes)
    assert scenes[0]["timeline_start_s"] == 0.0
    assert max(s["timeline_start_s"] + s["target_duration_s"] for s in scenes) == pytest.approx(
        80.56, abs=0.05
    )

    # The compiler must allocate distinct 10-20s stock assets to all paced
    # shots; neither the tail gap nor the close-reuse QC failure may recur.
    stock_refs = []
    media_meta = {}
    for index in range(stock_count):
        art = ctx.write_artifact(
            f"stock clip {index}".encode(),
            media_type="video/mp4",
            adapter_id="test_stock",
            adapter_version="1",
        )
        art["query"] = f"query {index // 5}"
        stock_refs.append(art)
        media_meta[art["artifact_id"]] = {
            "duration_s": 10.0 if index % 2 else 20.0,
            "kind": "video",
        }
    narration = ctx.write_artifact(
        b"RIFF mock narration",
        media_type="audio/wav",
        adapter_id="test_voice",
        adapter_version="1",
    )
    timeline_result = EditPlanCompiler(ctx).execute(
        TimelineBuildingRequest(
            tenant_id="tenant_test",
            job_id="job_edit",
            edit_plan_ref=ArtifactRef.model_validate(result["artifacts"][0]),
            style_profile_hash="style_hash",
            format="long_form",
            params={
                "timeline_id": "tl_edit",
                "job_id": "job_edit",
                "tenant_id": "tenant_test",
                "assets": {
                    "stock": stock_refs[0],
                    "stock_clips": stock_refs,
                    "narration": narration,
                },
                "media_meta": media_meta,
                "total_duration_s": 80.56,
                "style_transitions": ["cut", "zoom"],
            },
        )
    )
    timeline = json.loads(ctx.read_bytes(timeline_result["artifacts"][0]["artifact_id"]))
    clips = timeline["video_clips"]
    unique_assets = {c["artifact"]["artifact_id"] for c in clips}
    if allow_reuse:
        assert len(unique_assets) <= stock_count < len(clips)
        assert all(
            clips[i]["artifact"]["artifact_id"] != clips[i - 1]["artifact"]["artifact_id"]
            for i in range(1, len(clips))
        )
    else:
        assert len(unique_assets) == len(clips)
    assert max(c["source_out_s"] - c["source_in_s"] for c in clips) <= 4.0
    assert max(
        c["timeline_start_s"] + c["source_out_s"] - c["source_in_s"] for c in clips
    ) == pytest.approx(80.56, abs=0.05)


def test_timeline_follows_actual_narration_when_longer_than_target() -> None:
    from vp.pipeline import effective_timeline_duration

    # The real first preview had an 80s target and an 80.56s narration/caption.
    assert effective_timeline_duration(80.0, 80.56, 80.56) == pytest.approx(80.56)
