"""A picture retry must not hand back the clips already on the preview."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from vp.adapters.builtins.text_adapters import LIC_MIT
from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.manifest import AdapterManifest
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import Capability
from vp.contracts.capabilities import StockSearchRequest, StockSearchResult
from vp.db.models import Base
from vp.pipeline import clip_ids_in_timeline
from vp.providers.pixabay import _SEARCH_CACHE, PixabayStock
from vp.stages import StageRunner
from vp.storage import ArtifactStore, FilesystemObjectStore


def test_clip_ids_come_from_the_preview_timeline() -> None:
    assert clip_ids_in_timeline(
        {
            "video_clips": [
                {"visual_intent": {"provider_clip_id": "11"}},
                {"visual_intent": {"provider_clip_id": "11"}},
                {"visual_intent": {}},
                {"visual_intent": {"provider_clip_id": "22"}},
            ]
        }
    ) == ["11", "22"]


class _Session:
    def __init__(self) -> None:
        self._objs: dict[tuple[type, str], object] = {}

    def add(self, obj: object) -> None:
        key = getattr(obj, "artifact_id", None)
        if key is not None:
            self._objs[(type(obj), str(key))] = obj

    def flush(self) -> None:
        return None

    def get(self, model: type, pk: str) -> object | None:
        return self._objs.get((model, pk))


def _ctx(tmp_path: Path, transport: httpx.BaseTransport) -> AdapterRunContext:
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "obj"))
    (tmp_path / "obj").mkdir(parents=True, exist_ok=True)
    stage = StageContext(
        tenant_id="tenant_test",
        job_id="job_pix",
        stage="stock",
        store=store,
        profile_hashes={},
        run_id="job_pix",
    )
    return AdapterRunContext(
        stage_ctx=stage,
        stage_run_id="run_pix",
        extra={"run_id": "job_pix", "http_transport": transport},
    )


def test_a_warm_search_skips_clips_already_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("vp.providers.pixabay.stock_video_has_motion", lambda data: True)
    monkeypatch.setenv("PIXABAY_API_KEY", "test_pixabay_key")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    (approvals / "job_pix.json").write_text(
        json.dumps(
            {
                "provider": "pixabay",
                "max_budget_minor": 10000,
                "currency": "USD",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    searches = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal searches
        if "/videos/" in str(request.url):
            searches += 1
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "id": 11,
                            "duration": 12,
                            "pageURL": "https://pixabay.com/videos/id-11/",
                            "videos": {"medium": {"url": "https://cdn.pixabay.com/v/11.mp4"}},
                        },
                        {
                            "id": 22,
                            "duration": 12,
                            "pageURL": "https://pixabay.com/videos/id-22/",
                            "videos": {"medium": {"url": "https://cdn.pixabay.com/v/22.mp4"}},
                        },
                    ]
                },
            )
        if request.url.host == "cdn.pixabay.com":
            return httpx.Response(200, content=b"clip-" + request.url.path.encode())
        return httpx.Response(404)

    _SEARCH_CACHE.clear()
    ctx = _ctx(tmp_path, httpx.MockTransport(handler))
    voice = PixabayStock(ctx=ctx)
    first = voice.execute(
        StockSearchRequest(
            tenant_id="tenant_test",
            job_id="job_pix",
            queries=("oil tanker",),
            aspect_ratio="16:9",
            max_candidates=1,
        )
    )
    second = voice.execute(
        StockSearchRequest(
            tenant_id="tenant_test",
            job_id="job_pix",
            queries=("oil tanker",),
            aspect_ratio="16:9",
            max_candidates=1,
            representation_rules={"excluded_pixabay_ids": ["11"]},
        )
    )
    first_id = (first.get("candidates") or first["extra"]["candidates"])[0].provider_clip_id
    second_id = (second.get("candidates") or second["extra"]["candidates"])[0].provider_clip_id
    assert first_id == "11"
    assert second_id == "22"
    assert searches == 1


class _RecordingStock:
    adapter_id = "recording_stock"
    version = "1.0.0"
    calls = 0

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.STOCK_BROLL,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext) -> None:
        self.ctx = ctx

    def execute(self, request: StockSearchRequest) -> dict[str, object]:
        _RecordingStock.calls += 1
        rules = request.representation_rules if isinstance(request.representation_rules, dict) else {}
        excluded = {str(item) for item in rules.get("excluded_pixabay_ids") or []}
        chosen = next(item for item in ("11", "22") if item not in excluded)
        art = self.ctx.write_artifact(
            chosen.encode(),
            media_type="video/mp4",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return {
            "request_id": "req_stock",
            "adapter_id": self.adapter_id,
            "adapter_version": self.version,
            "artifacts": [art],
        }


def test_the_stage_cache_misses_when_clips_are_excluded(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    registry = AdapterRegistry()
    registry.register(_RecordingStock.manifest(), _RecordingStock)
    runner = StageRunner(registry, store)
    stage = StageContext(
        tenant_id="tenant_test",
        job_id="job_retry",
        stage="stock",
        store=store,
        profile_hashes={},
    )
    _RecordingStock.calls = 0
    plain = StockSearchRequest(
        tenant_id="tenant_test",
        job_id="job_retry",
        queries=("oil tanker",),
        aspect_ratio="16:9",
        max_candidates=1,
    )
    first_run, first = runner.execute(stage, adapter_id="recording_stock", request=plain, result_type=StockSearchResult)
    second_run, second = runner.execute(stage, adapter_id="recording_stock", request=plain, result_type=StockSearchResult)
    excluded = plain.model_copy(update={"representation_rules": {"excluded_pixabay_ids": ["11"]}})
    third_run, third = runner.execute(stage, adapter_id="recording_stock", request=excluded, result_type=StockSearchResult)

    assert first_run.status == "succeeded"
    assert second_run.status == "cached"
    assert third_run.status == "succeeded"
    assert _RecordingStock.calls == 2
    assert store.get_bytes(first.artifacts[0].artifact_id) == b"11"
    assert second.artifacts[0].artifact_id == first.artifacts[0].artifact_id
    assert store.get_bytes(third.artifacts[0].artifact_id) == b"22"
    session.close()
