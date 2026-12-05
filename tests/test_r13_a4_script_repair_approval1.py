"""Tests for Task 13 Item A4: Script repair round for unsupported claims and Approval 1 bundle.

Requirements:
- For claims that are unsupported or conflicting:
  - Run repair round for script generation with explicit instructions.
  - Re-extract and re-check claims against sources.
  - Record before/after view of every sentence changed or removed automatically.
  - Approval 1 must show:
    - before/after view of sentences changed/removed;
    - research findings and sources;
    - claim verification status;
    - estimated cost;
    - bound to hashes of final script and evidence package.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from vp.cli import app
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    BriefNormalizationRequest,
    BriefNormalizationResult,
    ClaimMapEntry,
    ClaimStatus,
    EvidenceReviewRequest,
    EvidenceReviewResult,
    Lang,
    NormalizedBrief,
    ResearchRequest,
    ResearchResult,
    ScriptReviewRequest,
    ScriptReviewResult,
    ScriptWritingRequest,
    ScriptWritingResult,
    ShotPlanningRequest,
    ShotPlanningResult,
    SourceRecord,
)
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.storage import FilesystemObjectStore


def test_approval1_bundle_retries_unsupported_claims_then_presents_complete_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When a script contains unsupported claims, retry script generation with explicit instructions."""
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    store = FilesystemObjectStore(work / "objects")
    db_url = f"sqlite:///{(work / 'job.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    from vp.db.base import Base

    Base.metadata.create_all(engine)

    job_id = "job_a4_retry"
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            state="created",
            format="long_form",
            language="ur",
        )
        session.add(job)

    script_attempts: list[dict[str, Any]] = []

    class MockScriptWriter:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_script"
            self.version = "1.0.0"

        def execute(self, req: ScriptWritingRequest) -> dict[str, Any]:
            script_attempts.append(dict(req.params))
            is_retry = bool(req.params.get("repair_instruction"))
            if not is_retry:
                # First draft contains an unsupported claim
                content = {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": "پاکستان نے چاند پر نیا خلائی اسٹیشن بنا لیا ہے۔",
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_2",
                            "text": "توانائی کے بحران سے نمٹنے کے لیے شمسی توانائی کے نئے منصوبے شروع کیے گئے ہیں۔",
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                    ]
                }
            else:
                # Repaired draft only contains verified facts
                content = {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": "پاکستان میں متبادل توانائی کے فروغ کے لیے نئے اقدامات کیے جا رہے ہیں۔",
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_2",
                            "text": "توانائی کے بحران سے نمٹنے کے لیے شمسی توانائی کے نئے منصوبے شروع کیے گئے ہیں۔",
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                    ]
                }
            raw = json.dumps(content).encode("utf-8")
            art = self.ctx.write_artifact(
                raw,
                media_type="application/json; charset=utf-8",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_script",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
            }

    class MockEvidenceReviewer:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_evidence"
            self.version = "1.0.0"

        def execute(self, req: EvidenceReviewRequest) -> dict[str, Any]:
            s_bytes = self.ctx.read_bytes(req.claims_ref.artifact_id)
            s_data = json.loads(s_bytes.decode("utf-8"))
            first_text = s_data["segments"][0]["text"]
            if "چاند" in first_text:
                # Unsupported claim on Moon space station
                claims = [
                    ClaimMapEntry(
                        claim_id="c1",
                        status=ClaimStatus.UNSUPPORTED,
                        statement="پاکستان نے چاند پر نیا خلائی اسٹیشن بنا لیا ہے",
                        note="No source mentions lunar station",
                    ),
                    ClaimMapEntry(
                        claim_id="c2",
                        status=ClaimStatus.SUPPORTED,
                        statement="شمسی توانائی کے نئے منصوبے",
                        source="Energy Report",
                        source_url="https://example.com/energy",
                    ),
                ]
            else:
                claims = [
                    ClaimMapEntry(
                        claim_id="c1",
                        status=ClaimStatus.SUPPORTED,
                        statement="متبادل توانائی کے فروغ کے اقدامات",
                        source="Energy Report",
                        source_url="https://example.com/energy",
                    ),
                    ClaimMapEntry(
                        claim_id="c2",
                        status=ClaimStatus.SUPPORTED,
                        statement="شمسی توانائی کے نئے منصوبے",
                        source="Energy Report",
                        source_url="https://example.com/energy",
                    ),
                ]
            payload = {"claim_map": [c.model_dump(mode="json") for c in claims]}
            art = self.ctx.write_artifact(
                json.dumps(payload).encode("utf-8"),
                media_type="application/json",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_ev",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
                "claim_map": claims,
                "unresolved_risks": (),
            }

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.manifest import AdapterManifest, LicenceInfo
    from vp.adapters.registry import AdapterRegistry
    from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
    from vp.profiles.style_profile import StyleProfile

    def make_manifest(aid: str, cap: Capability) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=aid,
            version="1.0.0",
            capability=cap,
            supported_contract_versions=(CONTRACT_SCHEMA_VERSION,),
            licences=LicenceInfo(code="MIT", commercial_use_status="cleared"),
            deterministic=True,
        )

    (work / "outputs").mkdir(parents=True, exist_ok=True)
    paths = PipelinePaths(work_dir=work, outputs_dir=work / "outputs")
    reg = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        reg.register(cls.manifest(), cls)

    reg.register(make_manifest("mock_script_writer", Capability.SCRIPT_WRITING), MockScriptWriter)
    reg.register(
        make_manifest("mock_evidence_reviewer", Capability.EVIDENCE_REVIEW), MockEvidenceReviewer
    )

    from vp.profiles.stack_profile import CapabilityBinding, load_stack_profile

    root_cfg = Path(__file__).resolve().parents[1] / "config"
    prof = load_stack_profile(root_cfg / "profiles" / "offline_fake.yaml")
    new_bindings = dict(prof.bindings)
    new_bindings["script_writing"] = CapabilityBinding(adapter="mock_script_writer", version="*")
    new_bindings["evidence_review"] = CapabilityBinding(
        adapter="mock_evidence_reviewer", version="*"
    )
    profile_doc = prof.model_copy(update={"bindings": new_bindings})

    with session_scope(engine) as session:
        pipeline = OfflinePipeline(session, reg, store, paths)

        report = pipeline.run(
            brief={"topic": "پاکستان کا توانائی بحران", "language": "ur", "target_duration_s": 150},
            owner_inserts=[],
            style=StyleProfile(name="test"),
            auto_approve=False,
            existing_job_id=job_id,
            stack_profile=profile_doc,
        )

    # Verify that script generation was retried exactly once with repair instructions
    assert len(script_attempts) == 2, f"Expected 2 script attempts, got {len(script_attempts)}"
    assert "repair_instruction" in script_attempts[1]
    repair_instruction = script_attempts[1]["repair_instruction"]
    assert "verified facts" in repair_instruction.lower()
    assert "do not start from scratch" in repair_instruction.lower()
    assert "Current script JSON:" in repair_instruction
    assert "پاکستان نے چاند پر نیا خلائی اسٹیشن بنا لیا ہے" in repair_instruction

    # Verify that pipeline paused at waiting_approval_1
    with session_scope(engine) as session:
        job = session.get(Job, job_id)
        assert job.state == "waiting_approval_1"

    # Verify approval 1 bundle contents
    ckpt_raw = store.get(f"checkpoints/{job_id}.json")
    ckpt = json.loads(ckpt_raw.decode("utf-8"))
    bundle = ckpt.get("approval1_bundle", {})

    assert "research_findings" in bundle or "sources" in bundle
    assert "sources" in bundle
    assert "script_ref" in bundle
    assert "script_sha256" in bundle
    assert "evidence_sha256" in bundle
    assert "claim_map" in bundle
    assert "estimated_cost" in bundle

    # Verify sentence before/after diff is recorded in bundle
    repaired_sentences = bundle.get("repaired_sentences", [])
    assert len(repaired_sentences) >= 1
    assert "چاند" in repaired_sentences[0].get("before", "")
    assert "متبادل توانائی" in repaired_sentences[0].get("after", "")

    # Verify `vp approvals show <job_id> approval1` displays all components to the human in one approval step
    runner = CliRunner()
    res = runner.invoke(
        app, ["approvals", "show", job_id, "approval1", "--db-url", db_url, "--work-dir", str(work)]
    )
    assert res.exit_code == 0, res.stdout
    assert "APPROVAL 1 REVIEW" in res.stdout
    assert "RESEARCH" in res.stdout
    assert "URDU SCRIPT" in res.stdout
    assert "CLAIM" in res.stdout
    assert "REPAIRED / REMOVED SENTENCES" in res.stdout
    assert "Before:" in res.stdout
    assert "After:" in res.stdout
    assert "Cost" in res.stdout or "COST" in res.stdout


def test_approval1_bundle_flags_unsupported_claims_when_retry_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When a script still has unsupported claims after retry, flag them clearly for the human."""
    work = tmp_path / "work2"
    work.mkdir(parents=True, exist_ok=True)
    store = FilesystemObjectStore(work / "objects")
    db_url = f"sqlite:///{(work / 'job2.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    from vp.db.base import Base

    Base.metadata.create_all(engine)

    job_id = "job_a4_flag"
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            state="created",
            format="long_form",
            language="ur",
        )
        session.add(job)

    script_attempts: list[dict[str, Any]] = []

    class MockPersistentUnsupportedScriptWriter:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_bad_script"
            self.version = "1.0.0"

        def execute(self, req: ScriptWritingRequest) -> dict[str, Any]:
            script_attempts.append(dict(req.params))
            content = {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": "یہ مکمل طور پر غیر تصدیق شدہ دعویٰ ہے۔",
                        "target_duration_s": 150.0,
                        "is_opinion": False,
                    }
                ]
            }
            raw = json.dumps(content).encode("utf-8")
            art = self.ctx.write_artifact(
                raw,
                media_type="application/json; charset=utf-8",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_script",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
            }

    class MockPersistentUnsupportedEvidenceReviewer:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_bad_evidence"
            self.version = "1.0.0"

        def execute(self, req: EvidenceReviewRequest) -> dict[str, Any]:
            claims = [
                ClaimMapEntry(
                    claim_id="c1",
                    status=ClaimStatus.UNSUPPORTED,
                    statement="غیر تصدیق شدہ دعویٰ",
                    note="Fails substantiation test",
                )
            ]
            payload = {"claim_map": [c.model_dump(mode="json") for c in claims]}
            art = self.ctx.write_artifact(
                json.dumps(payload).encode("utf-8"),
                media_type="application/json",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_ev",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
                "claim_map": claims,
                "unresolved_risks": ("Claim c1 is unsupported",),
            }

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.manifest import AdapterManifest, LicenceInfo
    from vp.adapters.registry import AdapterRegistry
    from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
    from vp.profiles.style_profile import StyleProfile

    def make_manifest(aid: str, cap: Capability) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=aid,
            version="1.0.0",
            capability=cap,
            supported_contract_versions=(CONTRACT_SCHEMA_VERSION,),
            licences=LicenceInfo(code="MIT", commercial_use_status="cleared"),
            deterministic=True,
        )

    (work / "outputs").mkdir(parents=True, exist_ok=True)
    paths = PipelinePaths(work_dir=work, outputs_dir=work / "outputs")
    reg = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        reg.register(cls.manifest(), cls)

    reg.register(
        make_manifest("mock_persistent_bad_script", Capability.SCRIPT_WRITING),
        MockPersistentUnsupportedScriptWriter,
    )
    reg.register(
        make_manifest("mock_persistent_bad_evidence", Capability.EVIDENCE_REVIEW),
        MockPersistentUnsupportedEvidenceReviewer,
    )

    from vp.profiles.stack_profile import CapabilityBinding, load_stack_profile

    root_cfg = Path(__file__).resolve().parents[1] / "config"
    prof = load_stack_profile(root_cfg / "profiles" / "offline_fake.yaml")
    new_bindings = dict(prof.bindings)
    new_bindings["script_writing"] = CapabilityBinding(
        adapter="mock_persistent_bad_script", version="*"
    )
    new_bindings["evidence_review"] = CapabilityBinding(
        adapter="mock_persistent_bad_evidence", version="*"
    )
    profile_doc = prof.model_copy(update={"bindings": new_bindings})

    from vp.failures import FailureType, PipelineFailure

    # Must fail closed after repair round if claim remains unsupported (§A4)
    with pytest.raises(PipelineFailure) as exc_info:
        with session_scope(engine) as session:
            pipeline = OfflinePipeline(session, reg, store, paths)
            pipeline.run(
                brief={"topic": "تحقیق", "language": "ur", "target_duration_s": 150},
                owner_inserts=[],
                style=StyleProfile(name="test"),
                auto_approve=False,
                existing_job_id=job_id,
                stack_profile=profile_doc,
            )

    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert (
        "unsupported" in exc_info.value.message.lower()
        or "repair round" in exc_info.value.message.lower()
    )
    # Must have attempted script repair
    assert len(script_attempts) == 2


def test_supplemental_research_includes_neutral_disconfirming_query_and_resolves_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Supplemental research runs at least one neutral or disconfirming query and resolves claim."""
    work = tmp_path / "work_supp"
    work.mkdir(parents=True, exist_ok=True)
    store = FilesystemObjectStore(work / "objects")
    db_url = f"sqlite:///{(work / 'job_supp.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    from vp.db.base import Base

    Base.metadata.create_all(engine)

    job_id = "job_a4_supp"
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            state="created",
            format="long_form",
            language="ur",
        )
        session.add(job)

    research_queries_seen: list[tuple[str, ...]] = []

    class MockSupplementalResearch:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_research_supp"
            self.version = "1.0.0"

        def execute(self, req: ResearchRequest) -> dict[str, Any]:
            queries = getattr(req, "queries", ())
            if queries:
                research_queries_seen.append(tuple(queries))
                # Return supplemental sources that substantiate the claim
                supp_src = SourceRecord(
                    url="https://example.com/supplemental-solar",
                    identifier="src_supp_1",
                    retrieved_at="2026-10-18T12:00:00Z",
                    title="Supplemental Report: Solar Expansion Confirmed",
                    publisher="energy_journal",
                    content_sha256="sha_supp_123",
                    publication_date="2026-10-15",
                    status="verified",
                )
                payload = {"sources": [supp_src.model_dump(mode="json")], "claim_map": []}
                art = self.ctx.write_artifact(
                    json.dumps(payload).encode("utf-8"),
                    media_type="application/json",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                )
                return {
                    "contract_version": "1",
                    "request_id": "req_supp",
                    "artifacts": [art],
                    "metrics": (),
                    "adapter_id": self.adapter_id,
                    "adapter_version": self.version,
                    "sources": (supp_src,),
                    "claim_map": (),
                    "unresolved_risks": (),
                }
            else:
                # Initial research: does not cover solar expansion
                init_src = SourceRecord(
                    url="https://example.com/general-news",
                    identifier="src_init_1",
                    retrieved_at="2026-10-18T10:00:00Z",
                    title="General News Update",
                    publisher="daily_news",
                    content_sha256="sha_init_123",
                    publication_date="2026-10-10",
                    status="verified",
                )
                payload = {"sources": [init_src.model_dump(mode="json")], "claim_map": []}
                art = self.ctx.write_artifact(
                    json.dumps(payload).encode("utf-8"),
                    media_type="application/json",
                    adapter_id=self.adapter_id,
                    adapter_version=self.version,
                )
                return {
                    "contract_version": "1",
                    "request_id": "req_init",
                    "artifacts": [art],
                    "metrics": (),
                    "adapter_id": self.adapter_id,
                    "adapter_version": self.version,
                    "sources": (init_src,),
                    "claim_map": (),
                    "unresolved_risks": (),
                }

    evidence_calls = 0

    class MockProgressiveEvidenceReviewer:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_progressive_evidence"
            self.version = "1.0.0"

        def execute(self, req: EvidenceReviewRequest) -> dict[str, Any]:
            nonlocal evidence_calls
            evidence_calls += 1
            src_bytes = self.ctx.read_bytes(req.sources_ref.artifact_id)
            src_data = json.loads(src_bytes.decode("utf-8"))
            has_supp = any("supplemental" in s.get("url", "") for s in src_data.get("sources", []))

            if not has_supp:
                # First pass: claim is unsupported
                claims = [
                    ClaimMapEntry(
                        claim_id="c1",
                        status=ClaimStatus.UNSUPPORTED,
                        statement="شمسی توانائی کا استعمال بڑھ رہا ہے",
                        note="No source mentions solar energy",
                    )
                ]
            else:
                # Second pass (with supplemental sources): claim is supported!
                claims = [
                    ClaimMapEntry(
                        claim_id="c1",
                        status=ClaimStatus.SUPPORTED,
                        statement="شمسی توانائی کا استعمال بڑھ رہا ہے",
                        source="Supplemental Report: Solar Expansion Confirmed",
                        source_url="https://example.com/supplemental-solar",
                        source_ids=("src_supp_1",),
                        publication_date="2026-10-15",
                    )
                ]
            payload = {"claim_map": [c.model_dump(mode="json") for c in claims]}
            art = self.ctx.write_artifact(
                json.dumps(payload).encode("utf-8"),
                media_type="application/json",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_ev_prog",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
                "claim_map": claims,
                "unresolved_risks": (),
            }

    class MockScriptWriterForSupp:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_script_supp"
            self.version = "1.0.0"

        def execute(self, req: ScriptWritingRequest) -> dict[str, Any]:
            content = {
                "segments": [
                    {
                        "segment_id": "seg_1",
                        "text": "شمسی توانائی کا استعمال بڑھ رہا ہے۔",
                        "target_duration_s": 150.0,
                        "source_ids": ["src_1"],
                        "is_opinion": False,
                    }
                ]
            }
            raw = json.dumps(content).encode("utf-8")
            art = self.ctx.write_artifact(
                raw,
                media_type="application/json; charset=utf-8",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_script",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
            }

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.manifest import AdapterManifest, LicenceInfo
    from vp.adapters.registry import AdapterRegistry
    from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
    from vp.profiles.style_profile import StyleProfile

    def make_manifest(aid: str, cap: Capability) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=aid,
            version="1.0.0",
            capability=cap,
            supported_contract_versions=(CONTRACT_SCHEMA_VERSION,),
            licences=LicenceInfo(code="MIT", commercial_use_status="cleared"),
            deterministic=True,
        )

    (work / "outputs").mkdir(parents=True, exist_ok=True)
    paths = PipelinePaths(work_dir=work, outputs_dir=work / "outputs")
    reg = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        reg.register(cls.manifest(), cls)

    reg.register(make_manifest("mock_research_supp", Capability.RESEARCH), MockSupplementalResearch)
    reg.register(
        make_manifest("mock_progressive_evidence", Capability.EVIDENCE_REVIEW),
        MockProgressiveEvidenceReviewer,
    )
    reg.register(
        make_manifest("mock_script_supp", Capability.SCRIPT_WRITING), MockScriptWriterForSupp
    )

    from vp.profiles.stack_profile import CapabilityBinding, load_stack_profile

    root_cfg = Path(__file__).resolve().parents[1] / "config"
    prof = load_stack_profile(root_cfg / "profiles" / "offline_fake.yaml")
    new_bindings = dict(prof.bindings)
    new_bindings["research"] = CapabilityBinding(adapter="mock_research_supp", version="*")
    new_bindings["evidence_review"] = CapabilityBinding(
        adapter="mock_progressive_evidence", version="*"
    )
    new_bindings["script_writing"] = CapabilityBinding(adapter="mock_script_supp", version="*")
    profile_doc = prof.model_copy(update={"bindings": new_bindings})

    with session_scope(engine) as session:
        pipeline = OfflinePipeline(session, reg, store, paths)
        report = pipeline.run(
            brief={"topic": "شمسی توانائی", "language": "ur", "target_duration_s": 150},
            owner_inserts=[],
            style=StyleProfile(name="test"),
            auto_approve=False,
            existing_job_id=job_id,
            stack_profile=profile_doc,
        )

    # 1. Verify supplemental research was run with at least one neutral or disconfirming query
    assert len(research_queries_seen) >= 1, "Supplemental research should have been executed"
    all_supp_queries = " ".join(research_queries_seen[0]).lower()
    assert any(
        kw in all_supp_queries
        for kw in ("controversy", "dispute", "fact check", "debunked", "refuted", "false")
    ), (
        f"Supplemental queries must include at least one neutral or disconfirming query, saw: {research_queries_seen[0]}"
    )

    # 2. Verify pipeline reached waiting_approval_1
    with session_scope(engine) as session:
        job = session.get(Job, job_id)
        assert job.state == "waiting_approval_1"

    # 3. Verify approval 1 bundle includes supplemental sources and evidence_sha256
    ckpt_raw = store.get(f"checkpoints/{job_id}.json")
    ckpt = json.loads(ckpt_raw.decode("utf-8"))
    bundle = ckpt.get("approval1_bundle", {})
    assert "supplemental_sources" in bundle
    assert len(bundle["supplemental_sources"]) >= 1
    assert bundle["supplemental_sources"][0]["url"] == "https://example.com/supplemental-solar"
    assert "evidence_sha256" in bundle
    assert len(bundle["evidence_sha256"]) == 64  # valid SHA-256 hex string

    # 4. Verify CLI output shows Supplemental Sources Used
    runner = CliRunner()
    res = runner.invoke(
        app, ["approvals", "show", job_id, "approval1", "--db-url", db_url, "--work-dir", str(work)]
    )
    assert res.exit_code == 0, res.stdout
    assert "Supplemental Sources Used:" in res.stdout
    assert "https://example.com/supplemental-solar" in res.stdout
    assert "Evidence Package SHA256:" in res.stdout


def test_approval1_bound_to_script_and_evidence_hashes(tmp_path: Path) -> None:
    """Approval 1 required_config_hash binds to both script_sha256 and evidence_sha256."""
    from vp.approvals import create_approval, require_approved
    from vp.hashing import canonical_hash
    from vp.db.base import Base

    db_url = f"sqlite:///{(tmp_path / 'hash_bind.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    bundle = {
        "kind": "approval1",
        "job_id": "job_hb1",
        "script_sha256": "script_sha_original",
        "evidence_sha256": "evidence_sha_original",
        "review_verdict": "approve",
    }

    with session_scope(engine) as session:
        job = Job(id="job_hb1", tenant_id="t1", state="running", format="long_form", language="ur")
        session.add(job)
        apr1 = create_approval(
            session, tenant_id="t1", job_id="job_hb1", kind="approval1", bundle=bundle
        )
        apr1.decision = "approved"
        apr1.decided_by = "owner"
        session.commit()

        # Passes when bundle hash matches
        require_approved(
            session, job_id="job_hb1", kind="approval1", current_bundle_hash=canonical_hash(bundle)
        )

        # Fails if script_sha256 changes
        tampered_script_bundle = dict(bundle, script_sha256="script_sha_tampered")
        from vp.approvals import ApprovalError

        with pytest.raises(ApprovalError):
            require_approved(
                session,
                job_id="job_hb1",
                kind="approval1",
                current_bundle_hash=canonical_hash(tampered_script_bundle),
            )

        # Fails if evidence_sha256 changes
        tampered_ev_bundle = dict(bundle, evidence_sha256="evidence_sha_tampered")
        with pytest.raises(ApprovalError):
            require_approved(
                session,
                job_id="job_hb1",
                kind="approval1",
                current_bundle_hash=canonical_hash(tampered_ev_bundle),
            )


def test_a4_strips_leftover_unsupported_clauses_after_llm_rewrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the rewrite still contains an unsupported clause, drop it locally and pass."""
    work = tmp_path / "work_strip"
    work.mkdir(parents=True, exist_ok=True)
    store = FilesystemObjectStore(work / "objects")
    db_url = f"sqlite:///{(work / 'job.db').resolve().as_posix()}"
    engine = make_engine(db_url)
    from vp.db.base import Base

    Base.metadata.create_all(engine)
    job_id = "job_a4_strip"
    with session_scope(engine) as session:
        session.add(
            Job(
                id=job_id,
                tenant_id="tenant_default",
                state="created",
                format="long_form",
                language="ur",
            )
        )

    sourced = "بجلی کی قیمتوں میں 2 روپے 6 پیسے فی یونٹ کا اضافہ کیا گیا ہے۔"  # noqa: RUF001
    impact = "اس اضافے کا براہ راست اثر عوام کی زندگیوں پر پڑے گا۔"  # noqa: RUF001

    class MockStickyScript:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_sticky_script"
            self.version = "1.0.0"

        def execute(self, req: ScriptWritingRequest) -> dict[str, Any]:
            raw = json.dumps(
                {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": f"{sourced} {impact}",
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        }
                    ]
                }
            ).encode("utf-8")
            art = self.ctx.write_artifact(
                raw,
                media_type="application/json; charset=utf-8",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_script",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
            }

    class MockTextSensitiveEvidence:
        def __init__(self, ctx=None):
            self.ctx = ctx
            self.adapter_id = "mock_text_evidence"
            self.version = "1.0.0"

        def execute(self, req: EvidenceReviewRequest) -> dict[str, Any]:
            s_data = json.loads(self.ctx.read_bytes(req.claims_ref.artifact_id).decode("utf-8"))
            spoken = " ".join(seg.get("text", "") for seg in s_data.get("segments", []))
            claims = [
                ClaimMapEntry(
                    claim_id="c1",
                    status=ClaimStatus.SUPPORTED,
                    statement=sourced,
                    source="Tariff notice",
                )
            ]
            if impact in spoken:
                claims.append(
                    ClaimMapEntry(
                        claim_id="c2",
                        status=ClaimStatus.UNSUPPORTED,
                        statement=impact,
                        note="No source names household impact",
                    )
                )
            payload = {"claim_map": [c.model_dump(mode="json") for c in claims]}
            art = self.ctx.write_artifact(
                json.dumps(payload).encode("utf-8"),
                media_type="application/json",
                adapter_id=self.adapter_id,
                adapter_version=self.version,
            )
            return {
                "contract_version": "1",
                "request_id": "req_ev",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
                "claim_map": claims,
                "unresolved_risks": (),
            }

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.manifest import AdapterManifest, LicenceInfo
    from vp.adapters.registry import AdapterRegistry
    from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
    from vp.profiles.stack_profile import CapabilityBinding, load_stack_profile
    from vp.profiles.style_profile import StyleProfile

    def make_manifest(aid: str, cap: Capability) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=aid,
            version="1.0.0",
            capability=cap,
            supported_contract_versions=(CONTRACT_SCHEMA_VERSION,),
            licences=LicenceInfo(code="MIT", commercial_use_status="cleared"),
            deterministic=True,
        )

    (work / "outputs").mkdir(parents=True, exist_ok=True)
    paths = PipelinePaths(work_dir=work, outputs_dir=work / "outputs")
    reg = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        reg.register(cls.manifest(), cls)
    reg.register(make_manifest("mock_sticky_script", Capability.SCRIPT_WRITING), MockStickyScript)
    reg.register(
        make_manifest("mock_text_evidence", Capability.EVIDENCE_REVIEW),
        MockTextSensitiveEvidence,
    )
    root_cfg = Path(__file__).resolve().parents[1] / "config"
    prof = load_stack_profile(root_cfg / "profiles" / "offline_fake.yaml")
    new_bindings = dict(prof.bindings)
    new_bindings["script_writing"] = CapabilityBinding(adapter="mock_sticky_script", version="*")
    new_bindings["evidence_review"] = CapabilityBinding(adapter="mock_text_evidence", version="*")
    profile_doc = prof.model_copy(update={"bindings": new_bindings})

    with session_scope(engine) as session:
        pipeline = OfflinePipeline(session, reg, store, paths)
        report = pipeline.run(
            brief={
                "topic": "پاکستان میں بجلی کے نرخوں میں اضافہ",
                "language": "ur",
                "target_duration_s": 150,
                "script_style": "news",
            },
            owner_inserts=[],
            style=StyleProfile(name="test"),
            auto_approve=False,
            existing_job_id=job_id,
            stack_profile=profile_doc,
        )

    assert report.status == "waiting_approval"
    ckpt = json.loads(store.get(f"checkpoints/{job_id}.json").decode("utf-8"))
    script = json.loads(store.get(ckpt["script_ref"]["object_key"]).decode("utf-8"))
    spoken = " ".join(seg.get("text", "") for seg in script["segments"])
    assert sourced in spoken
    assert impact not in spoken
    bundle = ckpt["approval1_bundle"]
    assert any(impact in row.get("before", "") for row in bundle.get("repaired_sentences", []))
