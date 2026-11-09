"""Tests for NEXT_DEV_TASK_9 Item 2: The script review sees the script & structured verdict.

Requirements:
1. Send the full script text and the claim map in prompt.
2. Ask for a structured verdict (`approve` or `reject`) with reasons.
3. Parse the verdict; an unparseable reply is a typed failure (FailureType.INTEGRITY_FAILED).
4. A rejection stops the run before approval 1 (with reasons visible).
5. Show the review verdict and reasons in the approval-1 bundle and in `vp approvals show`.
6. Bind the reviewed text to the bundle by hash, so the owner reads exactly what the model reviewed.

Tests:
- a "reject" reply stops the run before gate 1, with its reasons visible;
- an unparseable reply fails;
- the reviewed script's hash matches the script in the bundle.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ScriptReviewRequest
from vp.failures import FailureType, PipelineFailure
from vp.providers.ollama import OllamaCloudScriptReview


def _make_ctx(
    tmp_path: Path, run_id: str, transport: httpx.BaseTransport, artifacts: dict[str, bytes]
):
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test script review",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self):
            self.run_id = run_id
            self.job_id = "job_test_review"
            self.tenant_id = "tenant_default"

    class FakeCtx:
        def __init__(self):
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_test_review"
            self.tenant_id = "tenant_default"
            self.stage_ctx = FakeStageCtx()
            self.artifacts: dict[str, bytes] = dict(artifacts)

        def read_bytes(self, aid: str) -> bytes:
            return self.artifacts.get(aid, b"{}")

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ):
            aid = f"art_{len(self.artifacts) + 1}"
            self.artifacts[aid] = data
            return ArtifactRef(
                artifact_id=aid,
                tenant_id=self.tenant_id,
                object_key=f"tenant_default/{aid}.json",
                sha256="fake_sha",
                media_type=media_type or "application/json",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )

    return FakeCtx()


def test_script_review_sends_full_script_and_claim_map(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OllamaCloudScriptReview prompt must contain the full script text and claim map."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    requests_sent: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8")) if req.content else {}
        requests_sent.append(body)
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "verdict": "approve",
                            "reasons": [
                                "Script adheres to factual claim map",
                                "Pacing is consistent",
                            ],
                        }
                    ),
                }
            },
        )

    script_data = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "مشرق وسطی میں کشیدگی کی وجہ سے خام تیل کی فراہمی متاثر ہو رہی ہے۔",
                "target_duration_s": 75.0,
            },
            {
                "segment_id": "seg_2",
                "text": "عالمی منڈی میں برینٹ خام تیل کی قیمتیں اسی ڈالر فی بیرل سے تجاوز کر گئی ہیں۔",
                "target_duration_s": 75.0,
            },
        ]
    }
    script_bytes = json.dumps(script_data).encode("utf-8")
    evidence_data = {
        "claim_map": [
            {
                "claim_id": "c1",
                "statement": "خام تیل کی فراہمی متاثر",
                "status": "supported",
                "source": "Reuters",
            },
            {
                "claim_id": "c2",
                "statement": "قیمتیں اسی ڈالر سے تجاوز",
                "status": "supported",
                "source": "Bloomberg",
            },
        ]
    }
    evidence_bytes = json.dumps(evidence_data).encode("utf-8")

    artifacts = {"art_script": script_bytes, "art_evidence": evidence_bytes}
    ctx = _make_ctx(tmp_path, "run_review_prompt", httpx.MockTransport(handler), artifacts)

    adapter = OllamaCloudScriptReview(ctx)
    req = ScriptReviewRequest(
        tenant_id="tenant_default",
        job_id="job_test_review",
        script_ref=ArtifactRef(
            artifact_id="art_script",
            tenant_id="tenant_default",
            object_key="art_script.json",
            sha256="sha_script",
            media_type="application/json",
            schema_version="1",
            size_bytes=len(script_bytes),
        ),
        evidence_ref=ArtifactRef(
            artifact_id="art_evidence",
            tenant_id="tenant_default",
            object_key="art_evidence.json",
            sha256="sha_evidence",
            media_type="application/json",
            schema_version="1",
            size_bytes=len(evidence_bytes),
        ),
    )

    res = adapter.execute(req)
    assert res is not None
    assert len(requests_sent) == 1
    prompt_str = json.dumps(requests_sent[0], ensure_ascii=False)

    # Must contain full script text
    assert "مشرق وسطی میں کشیدگی" in prompt_str
    assert "برینٹ خام تیل کی قیمتیں" in prompt_str
    # Must contain claim map
    assert "خام تیل کی فراہمی متاثر" in prompt_str
    assert "Reuters" in prompt_str


def test_unparseable_reply_fails_with_typed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unparseable reply or missing verdict must raise a typed PipelineFailure (INTEGRITY_FAILED)."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    for bad_content in [
        "I think the script looks good overall.",  # prose
        json.dumps({"opinion": "looks okay"}),  # JSON but no verdict
        json.dumps({"verdict": "maybe"}),  # Invalid verdict value
    ]:

        def handler(req: httpx.Request, bad_content: str = bad_content) -> httpx.Response:
            return httpx.Response(
                200, json={"message": {"role": "assistant", "content": bad_content}}
            )

        script_bytes = json.dumps({"segments": [{"segment_id": "s1", "text": "متن"}]}).encode(
            "utf-8"
        )
        ctx = _make_ctx(
            tmp_path, "run_bad_reply", httpx.MockTransport(handler), {"art_s": script_bytes}
        )
        adapter = OllamaCloudScriptReview(ctx)
        req = ScriptReviewRequest(
            tenant_id="tenant_default",
            job_id="job_test_review",
            script_ref=ArtifactRef(
                artifact_id="art_s",
                tenant_id="tenant_default",
                object_key="art_s.json",
                sha256="sha_s",
                media_type="application/json",
                schema_version="1",
                size_bytes=len(script_bytes),
            ),
        )

        with pytest.raises(PipelineFailure) as exc_info:
            adapter.execute(req)

        assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED


def test_reject_reply_stops_run_before_gate_1_with_reasons_visible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 'reject' reply stops the run before gate 1 (approval 1), with its reasons visible."""
    from vp.adapters.registry import AdapterRegistry
    from vp.db.models import Approval, Base, Job
    from vp.db.session import make_engine, session_scope
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.storage import FilesystemObjectStore

    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"
    monkeypatch.setenv("VP_DATABASE_URL", db_url)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    appr_dir = tmp_path / "run_approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    # Transport that rejects the script at script review
    def rejecting_transport(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "/api/web_search" in url:
            return httpx.Response(
                200, json={"results": [{"url": "https://example.com/oil", "title": "Oil Report"}]}
            )
        if "/api/web_fetch" in url:
            return httpx.Response(
                200,
                json={
                    "title": "Oil Report",
                    "content": "Crude oil details",
                    "publication_date": "2026-10-10",
                },
            )
        if "/api/chat" in url:
            body = json.loads(req.content.decode("utf-8")) if req.content else {}
            messages = body.get("messages", [])
            content_str = " ".join(m.get("content", "") for m in messages).lower()
            if "scriptwriter" in content_str or "script writing" in content_str:
                seg1 = (
                    "عالمی توانائی کی منڈی میں خام تیل کی قیمتوں میں مسلسل اتار چڑھاؤ دیکھا جا رہا ہے۔ "
                    "اوپیک اور اس کے اتحادی ممالک نے عالمی طلب اور رسد میں توازن برقرار رکھنے کے لیے پیداواری کوٹے پر نظر ثانی کی ہے۔ "
                    "مشرق وسطی میں جغرافیائی اور سیاسی کشیدگی کے باعث سمندری راستوں سے تیل کی ترسیل میں رکاوٹیں پیدا ہو رہی ہیں۔ "
                    "بین الاقوامی تجارتی اداروں کا کہنا ہے کہ پٹرولیم مصنوعات کی فراہمی میں کمی کے خطرات منڈی پر اثر انداز ہو رہے ہیں۔ "
                    "بڑے صنعتی ممالک اپنی معاشی سرگرمیوں کو برقرار رکھنے کے لیے توانائی کے متبادل ذرائع پر بھی غور کر رہے ہیں۔ "
                    "توانائی کے ماہرین کے مطابق مارکیٹ کے غیر یقینی حالات سرمایہ کاروں کے اعتماد کو بری طرح متاثر کر رہے ہیں۔ "
                    "ایشیائی مارکیٹوں میں خام تیل کے تجارتی حجم اور سپلائی چین میں غیر معمولی رکاوٹوں کا باریک بینی سے جائزہ لیا جا رہا ہے۔ "
                    "عالمی اقتصادی فورم کے مندوبین نے زور دیا ہے کہ توانائی کے شعبے میں طویل مدتی استحکام کے لیے تعاون کو فروغ دیا جائے۔"
                )
                seg2 = (
                    "ریفائنریوں کی سطح پر خام تیل کی پراسیسنگ اور ذخائر کی موجودہ صورتحال کا تفصیلی مشاہدہ جاری ہے۔ "
                    "حالیہ مالیاتی رپورٹوں میں یہ بات سامنے آئی ہے کہ صارفین کے لیے ایندھن کی قیمتیں براہ راست افراط زر سے جڑی ہیں۔ "
                    "مرکزی بینکوں کی شرح سود کی پالیسیاں بھی خام تیل کے سودوں اور سرمایہ کاری کے حجم پر گہرے اثرات مرتب کرتی ہیں۔ "
                    "ترقی پذیر معیشتوں کے لیے مہنگا تیل ادائیگیوں کے توازن اور بیرونی قرضوں کے بوجھ میں اضافے کا سبب بنتا ہے۔ "
                    "مستقبل کے تجارتی معاہدوں میں ماحول دوست توانائی اور روایتی ایندھن کے درمیان منصفانہ تقسیم کی کوششیں جاری ہیں۔ "
                    "عالمی سطح پر معاشی استحکام کے لیے توانائی کی منصفانہ قیمتوں کا تعین ناگزیر سمجھا جا رہا ہے۔ "
                    "بین الاقوامی مالیاتی اداروں نے خبردار کیا ہے کہ غیر متوازن پالیسیاں عالمی ترسیل کو مزید پیچیدہ بنا سکتی ہیں۔ "
                    "توانائی کی محفوظ منتقلی اور پائیدار معاشی ترقی کے اہداف کے حصول کے لیے تمام شراکت داروں کا اتفاق رائے ضروری ہے۔"
                )
                payload = {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": seg1,
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_2",
                            "text": seg2,
                            "target_duration_s": 75.0,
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
                            "content": json.dumps(payload, ensure_ascii=False),
                        }
                    },
                )
            if "research" in content_str:
                return httpx.Response(
                    200, json={"message": {"role": "assistant", "content": "Findings"}}
                )
            if "editorial" in content_str or "review script" in content_str:
                # REJECT VERDICT WITH EXPLICIT REASONS
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "verdict": "reject",
                                    "reasons": [
                                        "Unsubstantiated speculation on oil prices",
                                        "Tone does not meet neutral standard",
                                    ],
                                }
                            ),
                        }
                    },
                )
            if (
                "evidence review" in content_str
                or "factual claims" in content_str
                or "verified sources" in content_str
            ):
                import re

                raw_content = " ".join(m.get("content", "") for m in messages)
                matches = re.findall(r"-\s*\[(c\d+)\]\s*(.*)", raw_content)
                src_ids = re.findall(r"\[(src_[a-f0-9]+)\]", raw_content)
                src = src_ids[0] if src_ids else "src_1"
                claims_res = []
                for cid, stmt in matches:
                    claims_res.append(
                        {
                            "claim_id": cid,
                            "statement": stmt.strip(),
                            "status": "supported",
                            "source_ids": [src],
                            "source": "https://example.com/oil",
                            "publication_date": "2026-10-10",
                            "quote": "Crude oil details",
                            "note": "Verified factual claim",
                        }
                    )
                if not claims_res:
                    claims_res = [
                        {
                            "claim_id": "c1",
                            "statement": "تیل کی رپورٹ",
                            "status": "supported",
                            "source_ids": [src],
                            "source": "https://example.com/oil",
                            "publication_date": "2026-10-10",
                            "quote": "Crude oil details",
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
            return httpx.Response(200, json={"message": {"role": "assistant", "content": "{}"}})
        return httpx.Response(200, json={})

    from vp.providers.http import ProviderHTTPClient

    orig_init = ProviderHTTPClient.__init__

    def patched_init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(rejecting_transport)
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(ProviderHTTPClient, "__init__", patched_init)

    registry = AdapterRegistry()
    registry.discover_entry_points()
    from vp.profiles.style_profile import load_style_profile
    from vp.providers.ollama import (
        OllamaCloudEvidenceReview,
        OllamaCloudResearch,
        OllamaCloudScript,
        OllamaCloudScriptReview,
    )

    for cls in (
        OllamaCloudResearch,
        OllamaCloudScript,
        OllamaCloudEvidenceReview,
        OllamaCloudScriptReview,
    ):
        if cls.manifest().adapter_id not in registry._by_id:
            registry.register(cls.manifest(), cls)

    store = FilesystemObjectStore(work / "objects")
    paths = PipelinePaths(work_dir=work, outputs_dir=work / "outputs")

    brief = {
        "topic": "Oil Price Trends",
        "language": "ur",
        "format": "long_form",
        "target_duration_s": 150,
        "style": "fast_explainer",
        "profile": "ollama_cloud_elevenlabs_pixabay",
    }

    cfg_dir = Path(__file__).resolve().parents[1] / "config"
    from vp.profiles.stack_profile import load_stack_profile

    stack_profile = load_stack_profile(
        cfg_dir / "profiles" / "ollama_cloud_elevenlabs_pixabay.yaml"
    )
    style_profile = load_style_profile(cfg_dir / "style_profiles" / "fast_explainer.yaml")

    job_id = "job_test_reject"
    (appr_dir / f"{job_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud_elevenlabs_pixabay",
                "max_budget_minor": 10000,
                "currency": "USD",
                "purpose": "Test reject review",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    with session_scope(engine) as session:
        job_row = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Reject test",
            state="running",
            format=brief["format"],
            language=brief["language"],
            stack_profile=brief["profile"],
            style_profile=brief["style"],
        )
        session.add(job_row)
        session.flush()

        pipeline = OfflinePipeline(
            session=session,
            registry=registry,
            objects=store,
            paths=paths,
        )

        with pytest.raises(PipelineFailure) as exc_info:
            pipeline.run(
                brief=brief,
                tenant_id="tenant_default",
                auto_approve=False,
                owner_inserts=(),
                style=style_profile,
                stack_profile=stack_profile,
                existing_job_id=job_id,
            )

        # Must fail with typed failure
        assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
        err_msg = exc_info.value.message
        # Reasons must be visible in error message
        assert (
            "Unsubstantiated speculation on oil prices" in err_msg
            or "Tone does not meet neutral standard" in err_msg
        )

        # No approval 1 row must exist in the database (stopped before gate 1)
        approvals = session.query(Approval).all()
        assert len(approvals) == 0, f"Expected 0 approvals before gate 1, found {len(approvals)}"


def test_reviewed_script_hash_matches_script_in_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reviewed script's hash matches the script in the bundle and is displayed in vp approvals show."""
    import hashlib

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.registry import AdapterRegistry
    from vp.cli import app
    from vp.db.models import Approval, Base, Job
    from vp.db.session import make_engine, session_scope
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.providers.ollama import (
        OllamaCloudEvidenceReview,
        OllamaCloudResearch,
        OllamaCloudScript,
        OllamaCloudScriptReview,
        OllamaCloudShotPlanner,
    )
    from vp.storage import FilesystemObjectStore

    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"
    monkeypatch.setenv("VP_DATABASE_URL", db_url)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")

    appr_dir = tmp_path / "run_approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    def approving_transport(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "/api/web_search" in url:
            return httpx.Response(
                200, json={"results": [{"url": "https://example.com/oil", "title": "Oil Report"}]}
            )
        if "/api/web_fetch" in url:
            return httpx.Response(
                200,
                json={
                    "title": "Oil Report",
                    "content": "Crude oil details",
                    "publication_date": "2026-10-10",
                },
            )
        if "/api/chat" in url:
            body = json.loads(req.content.decode("utf-8")) if req.content else {}
            messages = body.get("messages", [])
            content_str = " ".join(m.get("content", "") for m in messages).lower()
            if "scriptwriter" in content_str or "script writing" in content_str:
                seg1 = (
                    "عالمی توانائی کی منڈی میں خام تیل کی قیمتوں میں مسلسل اتار چڑھاؤ دیکھا جا رہا ہے۔ "
                    "اوپیک اور اس کے اتحادی ممالک نے عالمی طلب اور رسد میں توازن برقرار رکھنے کے لیے پیداواری کوٹے پر نظر ثانی کی ہے۔ "
                    "مشرق وسطی میں جغرافیائی اور سیاسی کشیدگی کے باعث سمندری راستوں سے تیل کی ترسیل میں رکاوٹیں پیدا ہو رہی ہیں۔ "
                    "بین الاقوامی تجارتی اداروں کا کہنا ہے کہ پٹرولیم مصنوعات کی فراہمی میں کمی کے خطرات منڈی پر اثر انداز ہو رہے ہیں۔ "
                    "بڑے صنعتی ممالک اپنی معاشی سرگرمیوں کو برقرار رکھنے کے لیے توانائی کے متبادل ذرائع پر بھی غور کر رہے ہیں۔ "
                    "توانائی کے ماہرین کے مطابق مارکیٹ کے غیر یقینی حالات سرمایہ کاروں کے اعتماد کو بری طرح متاثر کر رہے ہیں۔ "
                    "ایشیائی مارکیٹوں میں خام تیل کے تجارتی حجم اور سپلائی چین میں غیر معمولی رکاوٹوں کا باریک بینی سے جائزہ لیا جا رہا ہے۔ "
                    "عالمی اقتصادی فورم کے مندوبین نے زور دیا ہے کہ توانائی کے شعبے میں طویل مدتی استحکام کے لیے تعاون کو فروغ دیا جائے۔"
                )
                seg2 = (
                    "ریفائنریوں کی سطح پر خام تیل کی پراسیسنگ اور ذخائر کی موجودہ صورتحال کا تفصیلی مشاہدہ جاری ہے۔ "
                    "حالیہ مالیاتی رپورٹوں میں یہ بات سامنے آئی ہے کہ صارفین کے لیے ایندھن کی قیمتیں براہ راست افراط زر سے جڑی ہیں۔ "
                    "مرکزی بینکوں کی شرح سود کی پالیسیاں بھی خام تیل کے سودوں اور سرمایہ کاری کے حجم پر گہرے اثرات مرتب کرتی ہیں۔ "
                    "ترقی پذیر معیشتوں کے لیے مہنگا تیل ادائیگیوں کے توازن اور بیرونی قرضوں کے بوجھ میں اضافے کا سبب بنتا ہے۔ "
                    "مستقبل کے تجارتی معاہدوں میں ماحول دوست توانائی اور روایتی ایندھن کے درمیان منصفانہ تقسیم کی کوششیں جاری ہیں۔ "
                    "عالمی سطح پر معاشی استحکام کے لیے توانائی کی منصفانہ قیمتوں کا تعین ناگزیر سمجھا جا رہا ہے۔ "
                    "بین الاقوامی مالیاتی اداروں نے خبردار کیا ہے کہ غیر متوازن پالیسیاں عالمی ترسیل کو مزید پیچیدہ بنا سکتی ہیں۔ "
                    "توانائی کی محفوظ منتقلی اور پائیدار معاشی ترقی کے اہداف کے حصول کے لیے تمام شراکت داروں کا اتفاق رائے ضروری ہے۔"
                )
                payload = {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": seg1,
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_2",
                            "text": seg2,
                            "target_duration_s": 75.0,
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
                            "content": json.dumps(payload, ensure_ascii=False),
                        }
                    },
                )
            if "research" in content_str:
                return httpx.Response(
                    200, json={"message": {"role": "assistant", "content": "Findings"}}
                )
            if "editorial" in content_str or "review script" in content_str:
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "verdict": "approve",
                                    "reasons": ["Editorial review passed", "Verified sources"],
                                }
                            ),
                        }
                    },
                )
            if (
                "evidence review" in content_str
                or "factual claims" in content_str
                or "verified sources" in content_str
            ):
                import re

                raw_content = " ".join(m.get("content", "") for m in messages)
                matches = re.findall(r"-\s*\[(c\d+)\]\s*(.*)", raw_content)
                src_ids = re.findall(r"\[(src_[a-f0-9]+)\]", raw_content)
                src = src_ids[0] if src_ids else "src_1"
                claims_res = []
                for cid, stmt in matches:
                    claims_res.append(
                        {
                            "claim_id": cid,
                            "statement": stmt.strip(),
                            "status": "supported",
                            "source_ids": [src],
                            "source": "https://example.com/oil",
                            "publication_date": "2026-10-10",
                            "quote": "Crude oil details",
                            "note": "Verified factual claim",
                        }
                    )
                if not claims_res:
                    claims_res = [
                        {
                            "claim_id": "c1",
                            "statement": "تیل کی رپورٹ",
                            "status": "supported",
                            "source_ids": [src],
                            "source": "https://example.com/oil",
                            "publication_date": "2026-10-10",
                            "quote": "Crude oil details",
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
            if "visual director" in content_str or "plan scenes" in content_str:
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
                                            "script_segment_ids": ["seg_1"],
                                            "visual_source": "stock",
                                            "visual_query": "oil refinery sunset",
                                            "reason": "refinery",
                                        },
                                        {
                                            "scene_id": "scene_2",
                                            "script_segment_ids": ["seg_2"],
                                            "visual_source": "stock",
                                            "visual_query": "oil trading market",
                                            "reason": "trading",
                                        },
                                    ]
                                }
                            ),
                        }
                    },
                )
            return httpx.Response(200, json={"message": {"role": "assistant", "content": "{}"}})
        return httpx.Response(200, json={})

    from vp.providers.http import ProviderHTTPClient

    orig_init = ProviderHTTPClient.__init__

    def patched_init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(approving_transport)
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(ProviderHTTPClient, "__init__", patched_init)

    registry = AdapterRegistry()
    registry.discover_entry_points()
    for _aid, bcls in BUILTIN_ADAPTERS.items():
        if _aid not in registry._by_id:
            registry.register(bcls.manifest(), bcls)
    for cls in (
        OllamaCloudResearch,
        OllamaCloudScript,
        OllamaCloudEvidenceReview,
        OllamaCloudScriptReview,
        OllamaCloudShotPlanner,
    ):
        if cls.manifest().adapter_id not in registry._by_id:
            registry.register(cls.manifest(), cls)

    store = FilesystemObjectStore(work / "objects")
    paths = PipelinePaths(work_dir=work, outputs_dir=work / "outputs")

    brief = {
        "topic": "Oil Price Trends",
        "language": "ur",
        "format": "long_form",
        "target_duration_s": 150,
        "style": "fast_explainer",
        "profile": "ollama_cloud_elevenlabs_pixabay",
    }

    cfg_dir = Path(__file__).resolve().parents[1] / "config"
    from vp.profiles.stack_profile import load_stack_profile
    from vp.profiles.style_profile import load_style_profile

    stack_profile = load_stack_profile(
        cfg_dir / "profiles" / "ollama_cloud_elevenlabs_pixabay.yaml"
    )
    style_profile = load_style_profile(cfg_dir / "style_profiles" / "fast_explainer.yaml")

    job_id = "job_test_approve"
    (appr_dir / f"{job_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud_elevenlabs_pixabay",
                "max_budget_minor": 10000,
                "currency": "USD",
                "purpose": "Test approve review",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )

    with session_scope(engine) as session:
        job_row = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Approve test",
            state="running",
            format=brief["format"],
            language=brief["language"],
            stack_profile=brief["profile"],
            style_profile=brief["style"],
        )
        session.add(job_row)
        session.flush()

        pipeline = OfflinePipeline(
            session=session,
            registry=registry,
            objects=store,
            paths=paths,
        )
        report = pipeline.run(
            brief=brief,
            tenant_id="tenant_default",
            auto_approve=False,
            owner_inserts=(),
            style=style_profile,
            stack_profile=stack_profile,
            existing_job_id=job_id,
        )

        job_id = report.job_id
        # Gate 1 approval created
        assert "approval1" in report.approvals

        # Check bundle in database
        apr = session.query(Approval).filter_by(job_id=job_id, kind="approval1").first()
        assert apr is not None
        ckpt = json.loads(store.get(f"checkpoints/{job_id}.json").decode("utf-8"))
        bundle = ckpt.get("approval1_bundle", {})
        assert bundle.get("review_verdict") == "approve"
        assert "Editorial review passed" in bundle.get("review_reasons", [])

        # Verify hash binding
        script_ref = bundle.get("script_ref", {})
        script_sha = script_ref.get("sha256")
        reviewed_sha = bundle.get("script_sha256")
        assert script_sha and reviewed_sha
        assert script_sha == reviewed_sha, (
            f"Script ref sha {script_sha} does not match reviewed sha {reviewed_sha}"
        )

        # Verify hash matches actual artifact content
        script_bytes = store.get(script_ref.get("object_key"))
        actual_hash = hashlib.sha256(script_bytes).hexdigest()
        assert reviewed_sha == actual_hash

    # Now verify vp approvals show <job_id> approval1
    runner = CliRunner()
    res = runner.invoke(
        app, ["approvals", "show", job_id, "approval1", "--work-dir", str(work), "--db-url", db_url]
    )
    assert res.exit_code == 0, f"vp approvals show failed: {res.output}"
    assert "EDITORIAL SCRIPT REVIEW" in res.output
    assert "approve" in res.output
    assert "Editorial review passed" in res.output
    assert reviewed_sha in res.output
