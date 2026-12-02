"""Canary test: verify zero secret leakage across full pipeline execution (NEXT_DEV_TASK_5.md).

Runs provider operations and mock pipeline execution with distinctive canary fake keys,
then searches every log line, artifact, database row, report, exception string, and URL
to prove the canary secrets appear nowhere.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    ResearchRequest,
    StockSearchRequest,
    VoiceRequest,
)
from vp.db.models import ArtifactRow, Job, LedgerEntry, StageRun
from vp.db.session import make_engine, session_scope
from vp.failures import PipelineFailure
from vp.ledger.service import LedgerService
from vp.profiles.targets import ResolvedTargets
from vp.providers.elevenlabs import ElevenLabsVoice
from vp.providers.http import ProviderHTTPClient
from vp.providers.ollama import OllamaCloudResearch
from vp.providers.openai import OpenAILLMResearch
from vp.providers.pixabay import PixabayStock
from vp.storage import ArtifactStore, FilesystemObjectStore

CANARY_OLLAMA = "CANARY_OLLAMA_SECRET_987654321_XYZABC"
CANARY_ELEVEN = "CANARY_ELEVEN_SECRET_123456789_FOOBAR"
CANARY_PIXABAY = "CANARY_PIXABAY_KEY_555666777_QUXBAZ"
CANARY_OPENAI = "CANARY_OPENAI_KEY_111222333_SECRET"
CANARY_HF = "CANARY_HF_TOKEN_444555666_TOKEN"
CANARY_YOUTUBE_CLIENT_ID = "CANARY_YT_CLIENT_ID_999888777_APPS_GOOGLE"
CANARY_YOUTUBE_CLIENT_SECRET = "CANARY_YT_CLIENT_SECRET_GOCSPX_333222111"
CANARY_YOUTUBE_REFRESH_TOKEN = "CANARY_YT_REFRESH_TOKEN_1_04AAAAABBBBB_XYZ"

ALL_CANARIES = (
    CANARY_OLLAMA,
    CANARY_ELEVEN,
    CANARY_PIXABAY,
    CANARY_OPENAI,
    CANARY_HF,
    CANARY_YOUTUBE_CLIENT_ID,
    CANARY_YOUTUBE_CLIENT_SECRET,
    CANARY_YOUTUBE_REFRESH_TOKEN,
)


class MockCanaryTransport(httpx.BaseTransport):
    def __init__(self) -> None:
        self.recorded_requests: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.recorded_requests.append(request)
        url_str = str(request.url)

        if "ollama.com" in url_str:
            if "/web_search" in url_str:
                return httpx.Response(
                    200,
                    json={
                        "results": [{"title": "Oil Market News", "url": "https://example.org/oil1"}]
                    },
                )
            if "/web_fetch" in url_str:
                return httpx.Response(
                    200,
                    json={"title": "Oil Article", "content": "Global crude oil prices rose."},
                )
            return httpx.Response(
                200,
                json={"message": {"role": "assistant", "content": "تیل کی قیمتوں پر تجزیہ"}},
            )

        if "api.elevenlabs.io" in url_str:
            return httpx.Response(
                200,
                json={
                    "audio_base64": "UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=",
                    "alignment": {
                        "characters": ["o", "i", "l"],
                        "character_start_times_seconds": [0.0, 0.1, 0.2],
                        "character_end_times_seconds": [0.1, 0.2, 0.3],
                    },
                },
                headers={"character-cost": "50"},
            )

        if "pixabay.com" in url_str:
            if "/videos/" in url_str:
                return httpx.Response(
                    200,
                    json={
                        "total": 1,
                        "hits": [
                            {
                                "id": 9999,
                                "pageURL": "https://pixabay.com/videos/id-9999/",
                                "duration": 10,
                                # Tags must satisfy query_tags_relevant for canary queries
                                # ("oil tanker", "crude refinery").
                                "tags": "oil, tanker, crude, refinery, ship",
                                "videos": {
                                    "medium": {
                                        "url": "https://cdn.pixabay.com/video/download.mp4",
                                        "thumbnail": "https://cdn.pixabay.com/thumb.jpg",
                                        "width": 1920,
                                        "size": 1000,
                                    }
                                },
                            }
                        ],
                    },
                )
            if "thumb.jpg" in url_str:
                return httpx.Response(
                    200,
                    content=b"\xff\xd8\xff\xd9",
                    headers={"content-type": "image/jpeg"},
                )
            if "download.mp4" in url_str:
                return httpx.Response(
                    200,
                    content=b"\x00\x00\x00 ftypmp42\x00\x00\x00\x00mp42isom",
                    headers={"content-type": "video/mp4"},
                )

        if "api.openai.com" in url_str:
            try:
                payload = json.loads(request.content.decode("utf-8")) if request.content else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                payload = {}
            messages = payload.get("messages") or []
            content = messages[0].get("content") if messages else None
            # Stock vision posts multimodal content with a data-URL thumbnail.
            if isinstance(content, list):
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps({"scores": [{"id": "9999", "score": 9}]})
                                }
                            }
                        ],
                        "usage": {"prompt_tokens": 20, "completion_tokens": 10},
                    },
                )
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "OpenAI research summary"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50},
                },
            )

        if "oauth2.googleapis.com" in url_str:
            return httpx.Response(
                200,
                json={
                    "access_token": "canary_access_token_123",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                },
            )

        if "www.googleapis.com" in url_str:
            if "/upload/youtube/v3/videos" in url_str:
                if request.method == "POST":
                    return httpx.Response(
                        200,
                        headers={
                            "Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=canary_session"
                        },
                    )
                return httpx.Response(200, json={"id": "canary_yt_vid_999"})
            if "/upload/youtube/v3/captions" in url_str:
                if request.method == "POST":
                    return httpx.Response(
                        200,
                        headers={
                            "Location": "https://www.googleapis.com/upload/youtube/v3/captions?upload_id=canary_cap_session"
                        },
                    )
                return httpx.Response(200, json={"id": "canary_yt_cap_888"})

        return httpx.Response(200, json={"status": "ok"})


def test_canary_leakage_audit_across_all_providers(monkeypatch, tmp_path: Path, caplog) -> None:
    monkeypatch.setattr("vp.providers.pixabay.stock_video_has_motion", lambda data: True)
    monkeypatch.setattr("vp.providers.pixabay.stock_video_geometry_ok", lambda data, **kwargs: True)
    monkeypatch.setattr(
        "vp.providers.pixabay.stock_video_scene_cut_count", lambda data, **kwargs: 0
    )
    monkeypatch.setattr(
        "vp.providers.pixabay.stock_video_has_burned_text", lambda data, **kwargs: False
    )
    """Execute all providers with distinctive canary keys and audit every log, artifact, and DB row."""
    caplog.set_level(logging.DEBUG)

    # 1. Inject high-entropy canary secrets
    monkeypatch.setenv("OLLAMA_API_KEY", CANARY_OLLAMA)
    monkeypatch.setenv("ELEVENLABS_API_KEY", CANARY_ELEVEN)
    monkeypatch.setenv("PIXABAY_API_KEY", CANARY_PIXABAY)
    monkeypatch.setenv("OPENAI_API_KEY", CANARY_OPENAI)
    monkeypatch.setenv("HF_TOKEN", CANARY_HF)
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", CANARY_YOUTUBE_CLIENT_ID)
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", CANARY_YOUTUBE_CLIENT_SECRET)
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", CANARY_YOUTUBE_REFRESH_TOKEN)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")

    db_path = tmp_path / "canary_test.db"
    engine = make_engine(f"sqlite:///{db_path}")

    from alembic import command
    from alembic.config import Config

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    command.upgrade(cfg, "head")

    # Re-attach caplog handler if fileConfig replaced root handlers, and force httpx to INFO
    if caplog.handler not in logging.getLogger().handlers:
        logging.getLogger().addHandler(caplog.handler)
    httpx_logger = logging.getLogger("httpx")
    httpx_logger.setLevel(logging.INFO)
    httpx_logger.disabled = False

    run_id = "run_canary_test_01"
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "canary_providers",
                "max_budget_minor": 100000,
                "currency": "USD",
                "purpose": "canary leak test",
                "approved_by": "security_test",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    transport = MockCanaryTransport()

    with session_scope(engine) as session:
        job = Job(
            id=run_id,
            tenant_id="tenant_canary",
            title="Canary Job",
            state="running",
            format="long_form",
            language="ur",
            stack_profile="ollama_cloud_elevenlabs_pixabay",
            style_profile="default",
            resolved_targets_hash="hash",
            stack_profile_hash="hash",
            style_profile_hash="hash",
        )
        session.add(job)
        session.flush()

        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        obj_dir = tmp_path / "objects"
        store = ArtifactStore(session, FilesystemObjectStore(obj_dir))
        sctx = StageContext(
            tenant_id="tenant_canary",
            job_id=run_id,
            stage="test",
            store=store,
            profile_hashes={},
            run_id=run_id,
        )
        ctx = AdapterRunContext(
            stage_ctx=sctx,
            stage_run_id=run_id,
            extra={"run_id": run_id, "http_transport": transport},
        )

        # 1. Execute Ollama Cloud research
        ol_research = OllamaCloudResearch(ctx=ctx)
        req_res = ResearchRequest(
            tenant_id="tenant_canary",
            job_id=run_id,
            topic="مشرق وسطی میں تیل کی قیمتیں",
            format_policy={"time_sensitive": True},
        )
        res_res = ol_research.execute(req_res)
        assert res_res["artifacts"]

        # 2. Execute ElevenLabs narration
        el_voice = ElevenLabsVoice(ctx=ctx)
        text_art = ctx.write_artifact(
            b'{"text": "Urdu narration script"}',
            media_type="application/json",
            adapter_id="canary_text",
            adapter_version="0.1.0",
        )
        req_voice = VoiceRequest(
            tenant_id="tenant_canary",
            job_id=run_id,
            text_ref=ArtifactRef.model_validate(text_art),
            language="ur",
        )
        res_voice = el_voice.execute(req_voice)
        assert res_voice["artifacts"]

        # 3. Execute Pixabay stock search & download
        from vp.providers.pixabay import FixtureScorer

        ctx.extra["stock_scorer"] = FixtureScorer(
            {"9999": 9.0}
        )  # canary focuses on secret leakage, not vision
        px_stock = PixabayStock(ctx=ctx)
        req_stock = StockSearchRequest(
            tenant_id="tenant_canary",
            job_id=run_id,
            queries=["oil tanker", "crude refinery"],
            aspect_ratio="16:9",
        )
        res_stock = px_stock.execute(req_stock)
        assert res_stock["artifacts"]

        # 4. Execute OpenAI research
        oa_research = OpenAILLMResearch(ctx=ctx)
        res_oa = oa_research.execute(req_res)
        assert res_oa["artifacts"]

        # 5. Execute YouTube Private Publisher
        from vp.contracts.capabilities import PublishRequest
        from vp.providers.youtube import YouTubePrivatePublisher

        yt_pub = YouTubePrivatePublisher(ctx=ctx)
        canary_meta = ctx.write_artifact(
            b'{"title": "Canary video", "description": "Canary desc"}',
            media_type="application/json",
            adapter_id="canary_meta",
            adapter_version="0.1.0",
        )
        canary_vid = ctx.write_artifact(
            b"fake_video_mp4_bytes",
            media_type="video/mp4",
            adapter_id="canary_render",
            adapter_version="0.1.0",
        )
        req_pub = PublishRequest(
            tenant_id="tenant_canary",
            job_id=run_id,
            video_ref=ArtifactRef.model_validate(canary_vid),
            metadata_ref=ArtifactRef.model_validate(canary_meta),
            visibility="private",
            dry_run=False,
            contains_synthetic_media=True,
        )
        res_pub = yt_pub.execute(req_pub)
        assert res_pub["artifacts"]

        # 5. Provoke policy and rate errors to test error messages
        client = ProviderHTTPClient(
            allowed_hosts=("pixabay.com",),
            run_id=run_id,
            transport=transport,
            ledger=ledger,
        )
        try:
            # Query with pixabay query string
            client.request_json(
                "GET", f"https://pixabay.com/api/videos/?key={CANARY_PIXABAY}&q=fail"
            )
        except PipelineFailure as pf:
            for c in ALL_CANARIES:
                assert c not in str(pf)

        session.commit()

    # AUDIT PHASE: Recursively scan EVERY file in tmp_path
    leaks: list[str] = []
    scanned_files = 0

    for path in tmp_path.rglob("*"):
        if path.is_file():
            scanned_files += 1
            content_bytes = path.read_bytes()
            for canary in ALL_CANARIES:
                canary_bytes = canary.encode("utf-8")
                if canary_bytes in content_bytes:
                    leaks.append(f"LEAK in file {path.relative_to(tmp_path)}: found {canary}")

    # AUDIT PHASE: Scan database tables
    with session_scope(engine) as session:
        # Check LedgerEntry
        entries = session.query(LedgerEntry).all()
        for e in entries:
            for canary in ALL_CANARIES:
                for col in e.__table__.columns.keys():
                    val = getattr(e, col)
                    if val and canary in str(val):
                        leaks.append(f"LEAK in LedgerEntry {e.id}.{col}: found {canary}")

        # Check ArtifactRow
        arts = session.query(ArtifactRow).all()
        for a in arts:
            for canary in ALL_CANARIES:
                for col in a.__table__.columns.keys():
                    val = getattr(a, col)
                    if val and canary in str(val):
                        leaks.append(f"LEAK in ArtifactRow {a.artifact_id}.{col}: found {canary}")

        # Check StageRun
        runs = session.query(StageRun).all()
        for r in runs:
            for canary in ALL_CANARIES:
                for col in r.__table__.columns.keys():
                    val = getattr(r, col)
                    if val and canary in str(val):
                        leaks.append(f"LEAK in StageRun {r.id}.{col}: found {canary}")

    # AUDIT PHASE: Scan all captured log records
    httpx_records = [r for r in caplog.records if "HTTP Request" in r.getMessage()]
    assert len(httpx_records) > 0, "No HTTP Request log records captured from httpx"

    for record in caplog.records:
        msg = record.getMessage()
        for canary in ALL_CANARIES:
            if canary in msg:
                leaks.append(f"LEAK in log line [{record.levelname}] {msg}: found {canary}")

    assert scanned_files > 0, "No files were scanned during canary audit"
    assert not leaks, f"Canary secrets leaked in {len(leaks)} location(s):\n" + "\n".join(leaks)
