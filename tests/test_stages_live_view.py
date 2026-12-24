"""Live stage-view facts: research queries, claims under review, and spend."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.context import StageContext
from vp.adapters.manifest import AdapterManifest, LicenceInfo
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
from vp.contracts.capabilities import (
    ClaimMapEntry,
    ClaimStatus,
    EvidenceReviewRequest,
    ResearchRequest,
    ResearchResult,
)
from vp.db.base import Base
from vp.db.models import Job, LedgerEntry
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import CapabilityBinding, load_stack_profile
from vp.profiles.style_profile import StyleProfile
from vp.stages import StageRunner
from vp.storage import ArtifactStore, FilesystemObjectStore

TENANT = "tenant_default"


def _make_runner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    job_id: str = "job_live",
    run_id: str = "run_live",
    budget_minor: int | None = None,
    spent_minor: int | None = None,
    registry: AdapterRegistry | None = None,
) -> tuple[StageRunner, Session, StageContext]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{(tmp_path / 'job.db').resolve().as_posix()}")
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add(Job(id=job_id, tenant_id=TENANT, title="live view"))
    if spent_minor is not None:
        session.add(
            LedgerEntry(
                id="led_live",
                tenant_id=TENANT,
                job_id=job_id,
                provider_id="fake",
                idempotency_key="idem_live",
                state="SETTLED",
                estimated_minor=spent_minor,
                settled_minor=spent_minor,
                stage="research",
            )
        )
    session.commit()

    approvals = tmp_path / "approvals"
    approvals.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    if budget_minor is not None:
        (approvals / f"{run_id}.json").write_text(
            json.dumps(
                {
                    "provider": "offline",
                    "max_budget_minor": budget_minor,
                    "currency": "USD",
                    "purpose": "live stage view test",
                    "approved_by": "owner",
                    "expires_at": "2099-01-01T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )

    if registry is None:
        registry = AdapterRegistry()
        for _adapter_id, cls in BUILTIN_ADAPTERS.items():
            registry.register(cls.manifest(), cls)
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    runner = StageRunner(registry, store)
    ctx = StageContext(
        tenant_id=TENANT,
        job_id=job_id,
        stage="research",
        store=store,
        profile_hashes={},
        run_id=run_id,
    )
    return runner, session, ctx


def _research_request(job_id: str = "job_live", **kwargs: Any) -> ResearchRequest:
    topic = kwargs.pop("topic", "solar energy")
    return ResearchRequest(tenant_id=TENANT, job_id=job_id, topic=topic, **kwargs)


def _line_with(err: str, needle: str) -> str:
    matching = [line for line in err.splitlines() if needle in line]
    assert matching, f"No line containing {needle!r} in:\n{err}"
    return matching[-1]


def test_research_start_prints_queries_and_caps_at_eight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runner, session, ctx = _make_runner(tmp_path, monkeypatch)
    request = _research_request(queries=tuple(f"query number {i}" for i in range(1, 11)))
    run, _result = runner.execute(
        ctx, adapter_id="fake_research", request=request, result_type=ResearchResult
    )
    session.close()
    err = capsys.readouterr().err

    assert run.status == "succeeded"
    for i in range(1, 9):
        assert f"query: query number {i}" in err
    assert "query: query number 9" not in err
    assert "query: query number 10" not in err
    assert "query: ... and 2 more" in err

    fallback_runner, fallback_session, fallback_ctx = _make_runner(
        tmp_path / "fallback", monkeypatch, job_id="job_topic_only"
    )
    fallback_req = _research_request(job_id="job_topic_only", topic="solo topic", queries=())
    fallback_runner.execute(
        fallback_ctx, adapter_id="fake_research", request=fallback_req, result_type=ResearchResult
    )
    fallback_session.close()
    fallback_err = capsys.readouterr().err
    assert "query: solo topic" in fallback_err


def test_finished_line_includes_spend_and_cap_when_approval_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runner, session, ctx = _make_runner(
        tmp_path, monkeypatch, budget_minor=5000, spent_minor=1234
    )
    run, _result = runner.execute(
        ctx,
        adapter_id="fake_research",
        request=_research_request(),
        result_type=ResearchResult,
    )
    session.close()
    err = capsys.readouterr().err
    finished = _line_with(err, "finished in")
    assert run.status == "succeeded"
    assert "spent $12.34 of $50.00 cap" in finished


def test_finished_line_has_spend_without_cap_when_no_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runner, session, ctx = _make_runner(tmp_path, monkeypatch, spent_minor=1234)
    runner.execute(
        ctx,
        adapter_id="fake_research",
        request=_research_request(),
        result_type=ResearchResult,
    )
    session.close()
    err = capsys.readouterr().err
    finished = _line_with(err, "finished in")
    assert "spent $12.34" in finished
    assert "cap" not in finished


def test_spend_read_error_does_not_fail_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runner, session, ctx = _make_runner(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "vp.ledger.service.spend_by_stage",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("ledger unavailable")),
    )
    run, _result = runner.execute(
        ctx,
        adapter_id="fake_research",
        request=_research_request(),
        result_type=ResearchResult,
    )
    session.close()
    err = capsys.readouterr().err
    assert run.status == "succeeded"
    assert "finished in" in err
    assert "spent $" not in err


def test_evidence_repair_prints_claim_lines_for_unsupported_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    work = tmp_path / "pipeline"
    work.mkdir(parents=True)
    (work / "outputs").mkdir()
    engine = create_engine(f"sqlite:///{(work / 'job.db').resolve().as_posix()}")
    Base.metadata.create_all(engine)
    job_id = "job_claim_lines"
    with Session(engine) as session:
        session.add(Job(id=job_id, tenant_id=TENANT, state="created"))
        session.commit()

    evidence_calls = 0
    unsupported_statements = (
        "Claim one is unsupported.",
        "Claim two is also unsupported.",
        "Claim three has no source.",
        "Claim four is disputed.",
        "Claim five is unverified.",
        "Claim six is rumored.",
        "Claim seven is an assertion.",
        "Claim eight is questionable.",
        "Claim nine should be capped.",
    )

    class MockEvidenceReviewer:
        def __init__(self, ctx: Any = None) -> None:
            self.ctx = ctx
            self.adapter_id = "mock_evidence_live"
            self.version = "1.0.0"

        def execute(self, req: EvidenceReviewRequest) -> dict[str, Any]:
            nonlocal evidence_calls
            evidence_calls += 1
            if evidence_calls == 1:
                claims = [
                    ClaimMapEntry(
                        claim_id=f"c{i}",
                        status=ClaimStatus.UNSUPPORTED,
                        statement=statement,
                        note="unsupported in fixture",
                    )
                    for i, statement in enumerate(unsupported_statements, start=1)
                ]
            else:
                claims = [
                    ClaimMapEntry(
                        claim_id="c1",
                        status=ClaimStatus.SUPPORTED,
                        statement=unsupported_statements[0],
                        source="Fixture source",
                        source_url="fixture://offline/source-1",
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
                "request_id": "req_ev_live",
                "artifacts": [art],
                "metrics": (),
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
                "claim_map": claims,
                "unresolved_risks": (),
            }

    registry = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        registry.register(cls.manifest(), cls)
    registry.register(
        AdapterManifest(
            adapter_id="mock_evidence_live",
            version="1.0.0",
            capability=Capability.EVIDENCE_REVIEW,
            supported_contract_versions=(CONTRACT_SCHEMA_VERSION,),
            licences=LicenceInfo(code="MIT", commercial_use_status="cleared"),
            deterministic=True,
        ),
        MockEvidenceReviewer,
    )
    root_cfg = Path(__file__).resolve().parents[1] / "config"
    profile = load_stack_profile(root_cfg / "profiles" / "offline_fake.yaml")
    bindings = dict(profile.bindings)
    bindings["evidence_review"] = CapabilityBinding(adapter="mock_evidence_live", version="*")
    profile = profile.model_copy(update={"bindings": bindings})

    store = FilesystemObjectStore(work / "objects")
    paths = PipelinePaths(work_dir=work, outputs_dir=work / "outputs")
    with Session(engine) as session:
        pipeline = OfflinePipeline(session, registry, store, paths)
        pipeline.run(
            brief={"topic": "solar energy", "language": "en", "target_duration_s": 60},
            owner_inserts=[],
            style=StyleProfile(name="test"),
            auto_approve=False,
            existing_job_id=job_id,
            stack_profile=profile,
        )
    err = capsys.readouterr().err
    for statement in unsupported_statements[:8]:
        assert f"claim: {statement}" in err
    assert "claim: Claim nine should be capped." not in err
    assert "claim: ... and 1 more" in err


def test_session_driver_passes_live_view_lines_through(capsys) -> None:
    from vp.session_driver import _echo_progress

    for line in (
        "query: tea history",
        "query (re-check): tea was first brewed in 2737 BC",
        "claim: tea was first brewed in 2737 BC",
        "Research: finished in 2.0s (openai) — 4 sources — spent $0.12 of $5.00 cap",
        "debug: internal noise",
    ):
        _echo_progress(line)
    err = capsys.readouterr().err
    assert "query: tea history" in err
    assert "query (re-check): tea was first brewed" in err
    assert "claim: tea was first brewed" in err
    assert "spent $0.12 of $5.00 cap" in err
    assert "debug: internal noise" not in err
