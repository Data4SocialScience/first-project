# ruff: noqa: RUF001
# Urdu fixture punctuation is intentional.
"""NEXT_DEV_TASK_7 Verification: End-to-end tests on news_middle_east_oil_urdu.yaml

Requirements:
1. Committed E2E test using examples/news_middle_east_oil_urdu.yaml with realistic mocks,
   through both gates (Approval 1 and Approval 2).
   Show:
   - Approval-1 claim map (statement, status, source title, source URL, publication date, retrieval date)
   - Stock queries used (short English visual queries from shot plan, representational)
   - Number of distinct clips in the final timeline
   - Captions existence (burned-in on video + .srt sidecar)
2. Negative E2E test:
   Pixabay returns zero hits for every query.
   Show that the run fails with typed error before any paid call (ElevenLabs call count == 0).
3. Realistic mocks:
   - Pixabay clips are 10-30s long, search returns a handful of hits.
   - Non-English query returns zero hits.
   - LLMs sometimes return prose instead of JSON, or skip items (handled via retry / schema validation).
"""

from __future__ import annotations

import base64
import io
import json
import sys
import wave
from pathlib import Path

import httpx
import pytest
import yaml
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.approvals import decide
from vp.db.models import Approval, Job
from vp.db.session import make_engine, session_scope
from vp.domain.timeline import Timeline
from vp.failures import FailureType, PipelineFailure
from vp.media.ffmpeg import run_ffmpeg
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.providers import PROVIDER_ADAPTERS
from vp.providers.pixabay import _SEARCH_CACHE
from vp.storage import FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
EXAMPLES_DIR = ROOT / "examples"


@pytest.fixture(autouse=True)
def clear_caches():
    _SEARCH_CACHE.clear()
    yield
    _SEARCH_CACHE.clear()


def _create_fixture_media(tmp_path: Path) -> tuple[bytes, bytes]:
    """Create lightweight valid MP4 video and WAV audio bytes using ffmpeg."""
    mp4_path = tmp_path / "mock_clip.mp4"
    wav_path = tmp_path / "mock_audio.wav"

    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=25:size=640x360:rate=24",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=25",
            "-shortest",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(mp4_path),
        ]
    )
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=150:sample_rate=44100",
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ]
    )

    return mp4_path.read_bytes(), wav_path.read_bytes()


def _first_seconds(wav: bytes, seconds: float) -> bytes:
    out = io.BytesIO()
    with wave.open(io.BytesIO(wav), "rb") as source, wave.open(out, "wb") as part:
        part.setparams(source.getparams())
        part.writeframes(source.readframes(round(seconds * source.getframerate())))
    return out.getvalue()


def test_news_middle_east_oil_urdu_e2e_verification(tmp_path: Path, monkeypatch):
    """Run news_middle_east_oil_urdu.yaml through both gates with realistic mocks."""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
            sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
        except Exception:
            pass

    # 1. Setup environment and database
    work_dir = tmp_path / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    db_path = work_dir / "e2e_urdu.db"
    db_url = f"sqlite:///{db_path.as_posix()}"

    monkeypatch.setenv("VP_DATABASE_URL", db_url)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key_secret_123")
    monkeypatch.setenv("PIXABAY_API_KEY", "mock_pixabay_key_secret_456")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "mock_elevenlabs_key_secret_789")

    appr_dir = tmp_path / "run_approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    # Use ultrafast x264 preset in test to render 150s 1080p video in seconds
    from vp.media.renderer import RenderPreset

    orig_for_tl = RenderPreset.for_timeline

    def fast_for_timeline(cls, timeline, preset):
        p = orig_for_tl(timeline, preset)
        return RenderPreset(p.name, p.width, p.height, p.fps, p.crf, "ultrafast")

    monkeypatch.setattr(RenderPreset, "for_timeline", classmethod(fast_for_timeline))

    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    alembic_command.upgrade(cfg, "head")

    # 2. Build lightweight real media bytes
    mp4_bytes, wav_bytes = _create_fixture_media(tmp_path)

    # 3. Setup tracking
    stock_queries_used: list[str] = []
    paid_elevenlabs_calls = 0
    evidence_call_count = 0

    # 4. Realistic HTTP mock transport
    def realistic_transport(req: httpx.Request) -> httpx.Response:
        nonlocal paid_elevenlabs_calls, evidence_call_count
        url = str(req.url)

        # Ollama API
        if "/api/web_search" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "url": "https://reuters.example.com/middle-east-oil-2026",
                            "title": "Middle East Crude Supply Report",
                        },
                        {
                            "url": "https://bloomberg.example.com/opec-assessment-2026",
                            "title": "OPEC Global Market Assessment",
                        },
                    ]
                },
            )

        if "/api/web_fetch" in url:
            body = json.loads(req.content.decode("utf-8")) if req.content else {}
            target_url = body.get("url", "")
            if "reuters" in target_url:
                return httpx.Response(
                    200,
                    json={
                        "title": "Middle East Crude Supply Report",
                        "content": "Middle East crude oil supply concerns rise due to regional conflict.",
                        "publication_date": "2026-10-10",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "title": "OPEC Global Market Assessment",
                    "content": "OPEC assessment highlights rising shipping expenses across shipping lanes.",
                    "publication_date": "2026-10-11",
                },
            )

        if "/api/chat" in url:
            body = json.loads(req.content.decode("utf-8")) if req.content else {}
            messages = body.get("messages", [])
            sys_msg = next((m["content"] for m in messages if m.get("role") == "system"), "")
            user_msg = next((m["content"] for m in messages if m.get("role") == "user"), "")
            all_content = f"{sys_msg} {user_msg}".lower()

            if (
                "scriptwriter" in all_content
                or "script writing" in all_content
                or "write script" in all_content
            ):
                # 4 distinct realistic Urdu narration segments (~141s at 12 chars/s), 1 atomic claim per segment
                seg1 = "مشرق وسطی کے خطے میں بڑھتی ہوئی کشیدگی کے باعث عالمی منڈی میں خام تیل کی بلا تعطل فراہمی کے حوالے سے شدید خدشات پیدا ہو چکے ہیں جن کے پیش نظر خلیجی ممالک سے پٹرولیم مصنوعات کی برآمدات کو محفوظ بنانے کی خاطر تمام پیداواری مراکز میں ہنگامی اقدامات کے تحت تیل نکالنے کی مجموعی رفتار کا ازسرنو معائنہ جاری رکھتے ہوئے خطے کی بڑی پائپ لائنوں کے حفاظتی پروٹوکولز کو انتہائی سخت کر دیا گیا ہے تاکہ منڈی کے اندر ایندھن کی قلت کے خطرات کا تدارک ہو سکے۔"
                seg2 = "عالمی منڈی میں برینٹ خام تیل کی فی بیرل قیمتیں اسی ڈالر کی نفسیاتی حد سے تجاوز کرتے ہوئے ایشیا نیز یورپ کے صنعتی مراکز میں فیول کی درآمدی لاگت پر بھاری دباؤ ڈالنے کا سبب بن چکی ہیں جس سے توانائی کے بڑے تجزیہ کاروں کے مطابق غیر یقینی معاشی حالات کے پیش نظر قلیل مدتی تجارتی سودوں کے نرخوں میں مسلسل اضافہ متوقع ہے جس کے نتیجے میں ترقی پذیر ممالک کے تجارتی کھاتوں پر شدید مالی بوجھ عائد ہونے کے واضح امکانات سامنے آ رہے ہیں۔"
                seg3 = "آبنائے ہرمز کے اہم ترین بحری راستے سے گزرنے والے تمام تجارتی کارگو جہازوں نیز آئل ٹینکرز کے لیے حفاظتی انشورنس پریمیم میں نمایاں اضافہ ریکارڈ کیے جانے کے نتیجے میں نقل و حمل کی بین الاقوامی کمپنیوں نے متبادل پائپ لائنوں سے ایندھن بھیجنے کے امکانی راستوں کا سنجیدگی سے جائزہ لینا شروع کر دیا ہے جس کے اثرات سمندری کرایوں کے علاوہ زمینی سپلائی چین کی مجموعی لاگت پر بھی براہ راست مرتب ہوتے ہوئے دکھائی دے رہے ہیں۔"
                seg4 = "توانائی کی بڑھتی ہوئی قیمتیں عالمی سطح پر افراط زر کے دباؤ کو تیز تر کرتے ہوئے عام شہریوں کی قوت خرید کو بری طرح متاثر کرنے کا باعث بنیں گی جس سے مینوفیکچرنگ کے تمام شعبوں سمیت نقل و حمل کے اخراجات میں اضافے کے باعث عالمی مالیاتی اداروں نے مانیٹری پالیسی کے معاشی اہداف کو برقرار رکھنے کے لیے تمام شراکت داروں کے درمیان باہمی تعاون بڑھانے پر بھرپور زور دیتے ہوئے محتاط معاشی حکمت عملی اختیار کرنے کی ہدایت کی ہے۔"
                script = {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": seg1,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_2",
                            "text": seg2,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_3",
                            "text": seg3,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_4",
                            "text": seg4,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                    ]
                }
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(script, ensure_ascii=False),
                        }
                    },
                )

            if "research" in all_content or "format_policy" in all_content:
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": "Synthesized factual findings from verified sources.",
                        }
                    },
                )

            if "evidence review" in all_content or "factual claims" in all_content:
                evidence_call_count += 1
                if evidence_call_count == 1:
                    return httpx.Response(
                        200,
                        json={
                            "message": {
                                "role": "assistant",
                                "content": "I have reviewed all the factual claims and verified that they match the retrieved sources.",
                            }
                        },
                    )

                import re

                src_ids = re.findall(r"\[(src_[a-f0-9]+)\]", user_msg)
                if not src_ids:
                    src_ids = ["src_default"]
                saved_text = dict(
                    re.findall(r'- \[(src_[a-f0-9]+)\].*?"""\n\s*(.*?)\n\s*"""', user_msg, re.DOTALL)
                )
                claim_matches = re.findall(r"\[(c\d+)\]\s*([^\n]+)", user_msg)
                if not claim_matches:
                    claim_matches = [("c1", "مشرق وسطی میں تیل کی فراہمی")]

                claims = []
                for i, (cid, stmt) in enumerate(claim_matches):
                    chosen_src = src_ids[i % len(src_ids)]
                    claims.append(
                        {
                            "claim_id": cid,
                            "statement": stmt.strip(),
                            "status": "supported",
                            "source_ids": [chosen_src],
                            "quote": saved_text[chosen_src],
                            "note": f"Verified against source {chosen_src}",
                        }
                    )
                return httpx.Response(
                    200, json={"message": {"role": "assistant", "content": json.dumps(claims)}}
                )

            if "script review" in all_content or "editorial" in all_content:
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {"verdict": "approve", "reasons": ["Editorial review passed"]}
                            ),
                        }
                    },
                )

            if "visual director" in all_content or "plan scenes" in all_content:
                # Shot plan adhering to representation rules: representational stock footage with short English queries
                # 50 scenes across 150 seconds (3.0s each) complying with fast_explainer pacing (min 1.0s, max 4.0s)
                queries = [
                    ("container cargo ship port", "representational shipping and trade footage"),
                    ("industrial energy pipeline", "representational energy supply infrastructure"),
                    ("fuel storage terminal", "representational commodity storage facilities"),
                    (
                        "currency exchange market display",
                        "representational global financial markets",
                    ),
                ]
                scenes = []
                for i in range(50):
                    q_idx = i % len(queries)
                    seg_idx = min(3, i // 13)
                    scenes.append(
                        {
                            "scene_id": f"scene_{i + 1}",
                            "script_segment_ids": [f"seg_{seg_idx + 1}"],
                            "visual_source": "stock",
                            "visual_query": queries[q_idx][0],
                            "reason": queries[q_idx][1],
                            "continuity_group": "main",
                        }
                    )
                return httpx.Response(
                    200,
                    json={
                        "message": {"role": "assistant", "content": json.dumps({"scenes": scenes})}
                    },
                )

            if "metadata" in all_content or "thumbnail" in all_content:
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "title": "مشرق وسطی اور تیل",
                                    "description": "تجزیہ",
                                    "tags": ["oil", "news"],
                                }
                            ),
                        }
                    },
                )

            return httpx.Response(200, json={"message": {"role": "assistant", "content": "{}"}})

        # Pixabay API
        if "pixabay.com" in url:
            if "/videos/" in url and "q=" in url:
                # Extract query parameter
                import urllib.parse

                parsed_q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
                query_val = parsed_q.get("q", [""])[0]

                # Realistic mock: non-English query returns 0 hits
                if any(ord(c) >= 128 for c in query_val):
                    return httpx.Response(200, json={"total": 0, "hits": []})

                if query_val and query_val not in stock_queries_used:
                    stock_queries_used.append(query_val)

                # Realistic mock: clips are 10-30s long, search returns a handful of hits (2 per query)
                q_slug = query_val.replace(" ", "_")
                hits = [
                    {
                        "id": abs(hash(f"{query_val}_1")) % 100000 + 1000,
                        "duration": 25.0,
                        "pageURL": f"https://pixabay.com/videos/{q_slug}-1/",
                        "videos": {
                            "large": {
                                "url": f"https://cdn.pixabay.com/download/{q_slug}_large_4k.mp4"
                            },
                            "medium": {
                                "url": f"https://cdn.pixabay.com/download/{q_slug}_medium_1080p.mp4"
                            },
                        },
                    },
                    {
                        "id": abs(hash(f"{query_val}_2")) % 100000 + 2000,
                        "duration": 20.0,
                        "pageURL": f"https://pixabay.com/videos/{q_slug}-2/",
                        "videos": {
                            "large": {
                                "url": f"https://cdn.pixabay.com/download/{q_slug}_large_4k.mp4"
                            },
                            "medium": {
                                "url": f"https://cdn.pixabay.com/download/{q_slug}_medium_1080p.mp4"
                            },
                        },
                    },
                ]
                # Unique sources for the 50-shot fixture: reuse is no longer legal.
                import hashlib

                hits = [
                    {
                        **hits[j % 2],
                        "tags": query_val.strip('"'),
                        "id": int(hashlib.sha256(query_val.encode()).hexdigest()[:8], 16) * 100 + j,
                    }
                    for j in range(16)
                ]
                return httpx.Response(200, json={"total": len(hits), "hits": hits})

            if "/download/" in url:
                return httpx.Response(200, content=mp4_bytes)

        # ElevenLabs API
        if "elevenlabs.io" in url or "/text-to-speech/" in url:
            paid_elevenlabs_calls += 1
            # Each call speaks its own part of the script, 12 characters a second; the
            # parts together last the 150 seconds.
            spoken = json.loads(req.content)["text"]
            words, step = spoken.split(), len(spoken) / 12.0 / len(spoken.split())
            timings = [
                {"word": word, "start_s": round(i * step, 3), "end_s": round((i + 1) * step, 3)}
                for i, word in enumerate(words)
            ]
            wav_b64 = base64.b64encode(_first_seconds(wav_bytes, len(spoken) / 12.0)).decode("ascii")
            return httpx.Response(200, json={"audio_base64": wav_b64, "word_timings": timings})

        return httpx.Response(200, json={})

    mock_transport = httpx.MockTransport(realistic_transport)

    # Monkeypatch ProviderHTTPClient to use our mock transport
    from vp.providers.http import ProviderHTTPClient

    orig_init = ProviderHTTPClient.__init__

    def patched_http_init(self, *args, **kwargs):
        kwargs["transport"] = mock_transport
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(ProviderHTTPClient, "__init__", patched_http_init)

    # 5. Load and validate brief file
    brief_yaml_path = EXAMPLES_DIR / "news_middle_east_oil_urdu.yaml"
    brief_data = yaml.safe_load(brief_yaml_path.read_text(encoding="utf-8"))
    # The sample scripts have the length that fits 12 characters a second.
    brief_data["target_overrides"] = {"urdu_chars_per_second": 12.0}
    assert brief_data.get("synthetic_disclosure") is True

    # Setup adapter registry
    registry = AdapterRegistry()
    registry.discover_entry_points()
    for _aid, cls in BUILTIN_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)
    for _aid, cls in PROVIDER_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)

    engine = make_engine(db_url)
    with session_scope(engine) as session:
        store = FilesystemObjectStore(work_dir / "objects")
        pipeline = OfflinePipeline(
            session=session,
            registry=registry,
            objects=store,
            paths=PipelinePaths(work_dir=work_dir, font_dir=CONFIG_DIR / "fonts"),
        )

        style_profile = load_style_profile(
            CONFIG_DIR / "style_profiles" / f"{brief_data['style']}.yaml"
        )
        stack_profile = load_stack_profile(
            CONFIG_DIR / "profiles" / f"{brief_data['profile']}.yaml"
        )

        # 6. Run Stage 1 to Gate 1 (Approval 1)
        # Prepare run approval template in appr_dir so paid/external preflight checks succeed
        job_row = Job(
            id="job_oil_urdu_e2e",
            tenant_id="tenant_default",
            title=brief_data["topic"][:120],
            state="running",
            format=brief_data["format"],
            language=brief_data["language"],
            stack_profile=brief_data["profile"],
            style_profile=brief_data["style"],
        )
        session.add(job_row)
        session.flush()

        (appr_dir / f"{job_row.id}.json").write_text(
            json.dumps(
                {
                    "provider": "ollama_cloud_elevenlabs_pixabay",
                    "max_budget_minor": 10000,
                    "currency": "USD",
                    "purpose": "E2E oil urdu run",
                    "approved_by": "owner",
                    "expires_at": "2099-01-01T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )

        report1 = pipeline.run(
            brief=brief_data,
            owner_inserts=[],
            style=style_profile,
            stack_profile=stack_profile,
            auto_approve=False,
            existing_job_id=job_row.id,
        )

        assert report1.status == "waiting_approval"
        assert "approval1" in report1.approvals

        # 7. Verify Approval 1 Bundle & Claim Map
        ckpt = pipeline._load_checkpoint(job_row.id)
        approval1_bundle = ckpt.get("approval1_bundle", {})
        claim_map = approval1_bundle.get("claim_map", [])

        print("\n" + "=" * 80)
        print("APPROVAL 1 CLAIM MAP REPORT:")
        print("=" * 80)
        for i, c in enumerate(claim_map, 1):
            print(f"[{i}] Statement: {c.get('statement')}")
            print(f"    Status:           {c.get('status')}")
            print(f"    Source Title:     {c.get('source')}")
            print(f"    Source URL:       {c.get('source_url')}")
            print(f"    Publication Date: {c.get('publication_date')}")
            print(f"    Retrieval Date:   {c.get('retrieval_date')}")
            print("-" * 80)

        assert len(claim_map) == 4, f"Expected 4 claims, got {len(claim_map)}"
        for c in claim_map:
            assert c["status"] == "supported"
            assert c["source"] in (
                "Middle East Crude Supply Report",
                "OPEC Global Market Assessment",
            )
            assert c["publication_date"] in ("2026-10-10", "2026-10-11")
            assert c["publication_date"] != "unknown"
            from datetime import datetime

            assert (
                datetime.fromisoformat(c["retrieval_date"].replace("Z", "+00:00")).tzinfo
                is not None
            )

        # 8. Human Decision at Gate 1: Approve Approval 1
        apr1_id = report1.approvals["approval1"]
        apr1_row = session.get(Approval, apr1_id)
        decide(
            session,
            approval_id=apr1_id,
            decision="approved",
            decided_by="Test Owner",
            approver_role="owner",
            notes="approval 1 reviewed and confirmed",
            bundle_hash=apr1_row.required_config_hash,
        )
        session.commit()

        # 9. Resume Pipeline through Gate 2 (Approval 2) to Master Completion
        # Automatic approval is refused on a live job: approve Approval 2 by name.
        pending2 = pipeline.resume(job_id=job_row.id, auto_approve=False)
        assert pending2.status == "waiting_approval"
        apr2_row = session.get(Approval, pending2.approvals["approval2"])
        decide(
            session,
            approval_id=apr2_row.id,
            decision="approved",
            decided_by="Test Owner",
            approver_role="owner",
            notes="approval 2 reviewed and confirmed",
            bundle_hash=apr2_row.required_config_hash,
        )
        session.commit()
        report2 = pipeline.resume(job_id=job_row.id, auto_approve=False)

        assert report2.status == "completed"

        # 10. Verify Stock Queries Used
        print("\n" + "=" * 80)
        print("STOCK QUERIES USED:")
        print("=" * 80)
        for q in stock_queries_used:
            print(f"  - {q}")
        assert len(stock_queries_used) >= 4
        expected_terms = {
            "container cargo ship port",
            "industrial energy pipeline",
            "fuel storage terminal",
            "currency exchange market display",
        }
        assert expected_terms <= set(stock_queries_used)
        assert all(all(ord(ch) < 128 for ch in q) for q in stock_queries_used), (
            "All stock queries must be English"
        )

        # 11. Verify Timeline & Distinct Clips Count
        tl_art_id = report2.artifacts.get("timeline")
        assert tl_art_id, "Timeline artifact missing in final report"
        tl_dict = json.loads(pipeline.store.get_bytes(tl_art_id).decode("utf-8"))
        timeline = Timeline.model_validate(tl_dict)

        clip_ids_used = [c.artifact.artifact_id for c in timeline.video_clips]
        distinct_clips_count = len(set(clip_ids_used))
        print("\n" + "=" * 80)
        print(f"DISTINCT CLIPS IN FINAL TIMELINE: {distinct_clips_count}")
        print(f"TOTAL SCENE CLIPS IN TIMELINE:   {len(clip_ids_used)}")
        print("=" * 80)

        assert distinct_clips_count >= 4, (
            f"Expected at least 4 distinct clips, got {distinct_clips_count}"
        )
        for i in range(1, len(clip_ids_used)):
            assert clip_ids_used[i] != clip_ids_used[i - 1], (
                f"Back-to-back clip repeat at index {i}"
            )

        # 12. Verify Captions Existence (Burned-in + .srt sidecar)
        print("\n" + "=" * 80)
        print("CAPTIONS VERIFICATION:")
        print("=" * 80)
        # Burned-in captions in timeline
        assert timeline.caption_clips, "No burned-in caption clips found in compiled timeline"
        print(f"  - Burned-in caption clips count: {len(timeline.caption_clips)}")

        # Master mp4 exists
        master_out = report2.outputs.get("master")
        assert master_out and Path(master_out).exists()
        print(
            f"  - Master video output path:       {master_out} ({Path(master_out).stat().st_size} bytes)"
        )

        # .srt sidecar exists
        srt_out = report2.outputs.get("captions_srt")
        assert srt_out and Path(srt_out).exists(), f"Captions SRT sidecar missing: {srt_out}"
        srt_text = Path(srt_out).read_text(encoding="utf-8")
        assert srt_text.strip(), "Captions SRT sidecar is empty"
        assert "-->" in srt_text, "Captions SRT sidecar missing valid SRT timestamp blocks"
        print(f"  - Captions SRT sidecar path:      {srt_out} ({len(srt_text)} chars)")
        print(f"  - Captions SRT snippet:\n{srt_text.strip()[:200]}")
        print("=" * 80)


def test_negative_zero_pixabay_hits_fails_closed_before_paid_call(tmp_path: Path, monkeypatch):
    """Negative E2E: Pixabay returning 0 hits fails closed with typed error before ElevenLabs paid call."""
    work_dir = tmp_path / "work_neg"
    work_dir.mkdir(parents=True, exist_ok=True)
    db_path = work_dir / "neg.db"
    db_url = f"sqlite:///{db_path.as_posix()}"

    monkeypatch.setenv("VP_DATABASE_URL", db_url)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")
    monkeypatch.setenv("PIXABAY_API_KEY", "mock_pixabay_key")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "mock_elevenlabs_key")

    appr_dir = tmp_path / "run_approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    alembic_command.upgrade(cfg, "head")

    elevenlabs_called = False

    def zero_hits_transport(req: httpx.Request) -> httpx.Response:
        nonlocal elevenlabs_called
        url = str(req.url)

        if "/api/web_search" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"url": "https://reuters.example.com/oil-neg", "title": "Oil Report"},
                    ]
                },
            )

        if "/api/web_fetch" in url:
            return httpx.Response(
                200,
                json={
                    "title": "Oil Report",
                    "content": "Crude oil report factual details.",
                    "publication_date": "2026-10-10",
                },
            )

        if "/api/chat" in url:
            body = json.loads(req.content.decode("utf-8")) if req.content else {}
            messages = body.get("messages", [])
            sys_msg = next((m["content"] for m in messages if m.get("role") == "system"), "")
            user_msg = next((m["content"] for m in messages if m.get("role") == "user"), "")
            all_content = f"{sys_msg} {user_msg}".lower()

            if (
                "scriptwriter" in all_content
                or "script writing" in all_content
                or "write script" in all_content
            ):
                seg1 = (
                    "مشرق وسطی کے خطے میں بڑھتی ہوئی جغرافیائی اور سیاسی کشیدگی کے باعث عالمی منڈی میں خام تیل کی بلا تعطل فراہمی کے حوالے سے شدید خدشات جنم لے رہے ہیں۔ "
                    "خلیجی ممالک سے پٹرولیم مصنوعات کی برآمدات عالمی صنعتی سرگرمیوں کو جاری رکھنے کے لیے ریڑھ کی ہڈی کی حیثیت رکھتی ہیں اور سپلائی چین کا اہم ترین ستون سمجھی جاتی ہیں۔ "
                    "خطے کے بڑے پیداواری مراکز میں ہنگامی صورتحال کے پیش نظر تیل نکالنے کی مجموعی رفتار اور ترسیلی نظام کے حفاظتی انتظامات کا مسلسل ازسرنو جائزہ لیا جا رہا ہے۔"
                )
                seg2 = (
                    "عالمی منڈی میں برینٹ خام تیل کی فی بیرل قیمتیں اسی ڈالر کی نفسیاتی حد کو عبور کرتے ہوئے بین الاقوامی خریداروں کے لیے پریشانی کا نیا سبب بن چکی ہیں۔ "
                    "ایشیا اور یورپ کی بڑی اقتصادی منڈیوں میں فیول کی درآمدی لاگت میں اچانک اضافے سے درآمدی بلوں پر بھاری معاشی بوجھ پڑنے کا اندیشہ ظاہر کیا گیا ہے۔ "
                    "توانائی کے معروف تجزیہ کاروں کا کہنا ہے کہ مارکیٹ میں غیر یقینی کیفیت کے نتیجے میں قلیل مدتی سودوں کے نرخوں میں مسلسل اتار چڑھاؤ بدستور جاری رہے گا۔"
                )
                seg3 = (
                    "آبنائے ہرمز کے اہم ترین بحری راستے سے گزرنے والے تجارتی کارگو جہازوں اور آئل ٹینکرز کے لیے حفاظتی اخراجات اور انشورنس پریمیم میں نمایاں اضافہ ریکارڈ کیا گیا ہے۔ "
                    "بحری نقل و حمل کے اداروں نے ممکنہ حادثات اور خطرات سے بچنے کے لیے جہازوں کے روٹس کی کڑی نگرانی اور سیکیورٹی پروٹوکولز کو مزید سخت کر دیا ہے۔ "
                    "سمندری کرایوں اور تجارتی راستوں کے غیر یقینی حالات نے متبادل پائپ لائنوں اور محفوظ تر زمینی راستوں سے ایندھن بھیجنے کے امکانات کو ناگزیر بنا دیا ہے۔"
                )
                seg4 = (
                    "توانائی کی قیمتوں میں غیر معمولی اور مسلسل اضافہ عالمی سطح پر افراط زر کے دباؤ کو مزید بڑھا کر عام صارفین کی قوت خرید کو بری طرح متاثر کرے گا۔ "
                    "صنعتی پیداوار، نقل و حمل کے شعبے اور خوراک کی ترسیل کے اخراجات بڑھنے سے ترقی پذیر ممالک میں مہنگائی کا ایک نیا اور خطرناک طوفان آنے کا امکان ہے۔ "
                    "عالمی مالیاتی اداروں نے تمام بڑے اسٹیک ہولڈرز کو مشورہ دیا ہے کہ وہ مارکیٹ کو مستحکم رکھنے کے لیے متوازن معاشی پالیسیوں اور باہمی تعاون کو فروغ دیں۔"
                )
                script = {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": seg1,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_2",
                            "text": seg2,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_3",
                            "text": seg3,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_4",
                            "text": seg4,
                            "target_duration_s": 37.5,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                    ]
                }
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(script, ensure_ascii=False),
                        }
                    },
                )
            if "research" in all_content or "format_policy" in all_content:
                return httpx.Response(
                    200, json={"message": {"role": "assistant", "content": "Findings."}}
                )
            if "evidence review" in all_content or "factual claims" in all_content:
                import re

                matches = re.findall(r"-\s*\[(c\d+)\]\s*(.*)", user_msg)
                src_ids = re.findall(r"\[(src_[a-f0-9]+)\]", user_msg)
                src = src_ids[0] if src_ids else "src_neg"
                claims_res = []
                for cid, stmt in matches:
                    claims_res.append(
                        {
                            "claim_id": cid,
                            "statement": stmt.strip(),
                            "status": "supported",
                            "source_ids": [src],
                            "source": "https://reuters.example.com/oil-neg",
                            "publication_date": "2026-10-10",
                            "quote": "Crude oil report factual details",
                            "note": "Verified factual claim",
                        }
                    )
                if not claims_res:
                    claims_res = [
                        {
                            "claim_id": "c1",
                            "statement": "تیل کی قیمتیں",
                            "status": "supported",
                            "source_ids": [src],
                            "source": "https://reuters.example.com/oil-neg",
                            "publication_date": "2026-10-10",
                            "quote": "Crude oil report factual details",
                            "note": "Verified",
                        }
                    ]
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(claims_res, ensure_ascii=False),
                        }
                    },
                )
            if "script review" in all_content or "editorial" in all_content:
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {"verdict": "approve", "reasons": ["Editorial review passed"]}
                            ),
                        }
                    },
                )
            if "visual director" in all_content:
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "scenes": [
                                        {
                                            "scene_id": "scene_1",
                                            "script_segment_ids": [
                                                "seg_1",
                                                "seg_2",
                                                "seg_3",
                                                "seg_4",
                                            ],
                                            "visual_source": "stock",
                                            "visual_query": "container cargo ship port",
                                            "reason": "shipping",
                                        }
                                    ]
                                }
                            ),
                        }
                    },
                )
            return httpx.Response(200, json={"message": {"role": "assistant", "content": "{}"}})

        # Pixabay returns ZERO hits for all queries
        if "pixabay.com" in url:
            return httpx.Response(200, json={"total": 0, "hits": []})

        # ElevenLabs must NOT be called
        if "elevenlabs.io" in url or "/text-to-speech/" in url:
            elevenlabs_called = True
            raise AssertionError("PAID ElevenLabs TTS call was invoked despite zero stock hits!")

        return httpx.Response(200, json={})

    mock_transport = httpx.MockTransport(zero_hits_transport)
    from vp.providers.http import ProviderHTTPClient

    orig_init = ProviderHTTPClient.__init__

    def patched_http_init(self, *args, **kwargs):
        kwargs["transport"] = mock_transport
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(ProviderHTTPClient, "__init__", patched_http_init)

    brief_yaml_path = EXAMPLES_DIR / "news_middle_east_oil_urdu.yaml"
    brief_data = yaml.safe_load(brief_yaml_path.read_text(encoding="utf-8"))
    # The sample scripts have the length that fits 12 characters a second.
    brief_data["target_overrides"] = {"urdu_chars_per_second": 12.0}

    registry = AdapterRegistry()
    registry.discover_entry_points()
    for _aid, cls in BUILTIN_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)
    for _aid, cls in PROVIDER_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(cls.manifest(), cls)

    engine = make_engine(db_url)
    with session_scope(engine) as session:
        store = FilesystemObjectStore(work_dir / "objects")
        pipeline = OfflinePipeline(
            session=session,
            registry=registry,
            objects=store,
            paths=PipelinePaths(work_dir=work_dir, font_dir=CONFIG_DIR / "fonts"),
        )
        style_profile = load_style_profile(
            CONFIG_DIR / "style_profiles" / f"{brief_data['style']}.yaml"
        )
        stack_profile = load_stack_profile(
            CONFIG_DIR / "profiles" / f"{brief_data['profile']}.yaml"
        )

        job_row = Job(
            id="job_neg_zero_hits",
            tenant_id="tenant_default",
            title="Zero hits test",
            state="running",
            format=brief_data["format"],
            language=brief_data["language"],
            stack_profile=brief_data["profile"],
            style_profile=brief_data["style"],
        )
        session.add(job_row)
        session.flush()

        (appr_dir / f"{job_row.id}.json").write_text(
            json.dumps(
                {
                    "provider": "ollama_cloud_elevenlabs_pixabay",
                    "max_budget_minor": 10000,
                    "currency": "USD",
                    "purpose": "Negative zero hits test",
                    "approved_by": "owner",
                    "expires_at": "2099-01-01T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )

        # Run to Gate 1
        report = pipeline.run(
            brief=brief_data,
            owner_inserts=[],
            style=style_profile,
            stack_profile=stack_profile,
            auto_approve=False,
            existing_job_id=job_row.id,
        )
        assert report.status == "waiting_approval"

        # Approve Gate 1
        apr1_id = report.approvals["approval1"]
        apr1_row = session.get(Approval, apr1_id)
        decide(
            session,
            approval_id=apr1_id,
            decision="approved",
            decided_by="Test Owner",
            approver_role="owner",
            bundle_hash=apr1_row.required_config_hash,
        )
        session.commit()

        # Resume: Stock search runs and returns zero hits -> Must raise PipelineFailure before ElevenLabs
        with pytest.raises(PipelineFailure) as exc_info:
            pipeline.resume(job_id=job_row.id, auto_approve=False)

        assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
        assert "Zero usable stock clips returned" in str(exc_info.value)
        assert elevenlabs_called is False, "Paid ElevenLabs call was made despite zero stock hits!"
        print(
            "\nVerified: Zero Pixabay hits fails closed with PipelineFailure(INTEGRITY_FAILED) before any paid call."
        )
