"""Test for Task 8 Item 3: Topic-specific stock terms are hard-coded.

Requirements:
1. src/vp/pipeline.py:573: if the shot plan has no usable English visual queries,
   the pipeline silently searches for "oil refinery", "crude oil tanker",
   "fuel pump" and "stock market chart", whatever the topic. Any other topic
   would get oil footage. Fail with a typed error instead.
2. The shot-planner prompt (src/vp/providers/ollama.py:541 and :547) uses the same
   oil examples for every topic. Build the examples from the brief's
   representation_rules, or use topic-neutral ones.
3. The end-to-end test's mock shot planner returns exactly the fallback queries,
   so it cannot tell planner output from the fallback. Give the mock different
   queries, and assert that those queries were the ones searched.
"""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

import pytest

from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.providers.ollama import OllamaCloudShotPlanner
from vp.storage import ArtifactStore, FilesystemObjectStore


def test_no_usable_english_queries_fails_with_typed_error(tmp_path: Path) -> None:
    """When shot plan has no usable English visual queries, pipeline must fail closed

    with PipelineFailure(FailureType.INTEGRITY_FAILED) instead of searching oil fallbacks.
    """
    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.registry import AdapterRegistry
    from vp.db.models import Base, Job
    from vp.db.session import make_engine, session_scope
    from vp.ids import new_id

    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    job_id = new_id("job")
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Non-oil topic",
            state="waiting_approval_1",
            format="long_form",
            language="ur",
            stack_profile="offline_fake",
            style_profile="fast_explainer",
        )
        session.add(job)
        session.flush()

        store = FilesystemObjectStore(work / "objects")
        art_store = ArtifactStore(session, store)

        # Script with Urdu text
        script_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps({"segments": [{"segment_id": "s1", "text": "اردو متن"}]}).encode(
                "utf-8"
            ),
            media_type="application/json",
        )
        script_ref = art_store.ref_dict(script_row.artifact_id)

        # Shot plan with NO usable English queries (empty and Urdu-only queries)
        shots_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps(
                {
                    "scenes": [
                        {"scene_id": "sc1", "visual_source": "stock", "visual_query": ""},
                        {
                            "scene_id": "sc2",
                            "visual_source": "stock",
                            "visual_query": "تیل ریفائنری",
                        },
                    ]
                }
            ).encode("utf-8"),
            media_type="application/json",
        )
        shots_ref = art_store.ref_dict(shots_row.artifact_id)

        approval1_bundle = {
            "kind": "approval1",
            "job_id": job_id,
            "script_ref": script_ref,
            "shots_ref": shots_ref,
            "claim_map": [],
        }

        checkpoint_data = {
            "job_id": job_id,
            "tenant_id": "tenant_default",
            "brief": {
                "topic": "quantum computing fundamentals",
                "language": "ur",
                "format": "long_form",
                "target_duration_s": 20,
            },
            "script_ref": script_ref,
            "shots_ref": shots_ref,
            "approval1_bundle": approval1_bundle,
            "fmt": "long_form",
            "format": "long_form",
            "language": "ur",
            "target_duration_s": 20,
            "style_name": "fast_explainer",
            "style_profile": load_style_profile(
                Path("config/style_profiles/fast_explainer.yaml")
            ).model_dump(mode="json"),
            "profile_hashes": {"style_profile": "hash1", "stack_profile": "hash2"},
            "stack_profile_name": "offline_fake",
            "render_shorts": False,
        }
        store.put(
            f"checkpoints/{job_id}.json",
            json.dumps(checkpoint_data).encode("utf-8"),
            "application/json",
        )

        from vp.approvals import create_approval, decide

        apr1 = create_approval(
            session,
            tenant_id="tenant_default",
            job_id=job_id,
            kind="approval1",
            bundle=approval1_bundle,
        )
        decide(
            session,
            approval_id=apr1.id,
            decision="approved",
            decided_by="owner",
            bundle_hash=apr1.required_config_hash,
        )

        registry = AdapterRegistry()
        for _adapter_id, cls in BUILTIN_ADAPTERS.items():
            registry.register(cls.manifest(), cls)

        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=work),
        )

        # Must fail closed with typed error PipelineFailure(FailureType.INTEGRITY_FAILED)
        with pytest.raises(PipelineFailure) as exc_info:
            pipeline.resume(job_id, auto_approve=True, approver="owner")

        assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
        assert "visual quer" in str(exc_info.value).lower()


def test_ollama_shot_planner_prompt_topic_neutral_and_rules() -> None:
    """Ollama shot planner prompt should not hardcode oil refinery/tanker examples

    unless specified in representation_rules.
    """
    # For a general educational topic without representation rules:
    # prompt should use topic-neutral examples, NOT oil refinery/crude oil tanker.
    planner = OllamaCloudShotPlanner()

    class FakeCtx:
        def read_bytes(self, aid: str) -> bytes:
            return json.dumps(
                {
                    "topic": "History of Architecture",
                    "topic_category": "education",
                }
            ).encode("utf-8")

    class FakeRequest:
        job_id = "test_job_1"
        brief_ref = type("Ref", (), {"artifact_id": "art_brief"})()

    planner.ctx = FakeCtx()

    captured_prompt = {}

    def fake_call_ollama(
        client, base_url, key, system, user, model, idempotency_key=None, **kwargs
    ):
        captured_prompt["system"] = system
        return json.dumps({"scenes": []}), type("Call", (), {"provider_request_id": "pr_1"})()

    import vp.providers.ollama as ollama_mod

    orig_call = ollama_mod._call_ollama_chat
    orig_client = ollama_mod._get_ollama_client
    ollama_mod._call_ollama_chat = fake_call_ollama
    ollama_mod._get_ollama_client = lambda ctx: (None, "http://fake", "key")

    try:
        with contextlib.suppress(Exception):
            planner.execute(FakeRequest())

        assert "system" in captured_prompt
        sys_prompt = captured_prompt["system"]
        # Must NOT hardcode oil refinery or crude oil tanker for architecture topic
        assert "oil refinery" not in sys_prompt
        assert "crude oil tanker" not in sys_prompt
        assert "fuel pump" not in sys_prompt

        # Now test with representation_rules specifying stock_terms
        class FakeRulesCtx:
            def read_bytes(self, aid: str) -> bytes:
                return json.dumps(
                    {
                        "topic": "Renewable Solar Energy",
                        "representation_rules": {
                            "stock_terms": [
                                "solar panel farm",
                                "wind turbine landscape",
                                "photovoltaic cell",
                            ]
                        },
                    }
                ).encode("utf-8")

        planner.ctx = FakeRulesCtx()
        with contextlib.suppress(Exception):
            planner.execute(FakeRequest())

        sys_prompt_rules = captured_prompt["system"]
        assert "solar panel farm" in sys_prompt_rules
    finally:
        ollama_mod._call_ollama_chat = orig_call
        ollama_mod._get_ollama_client = orig_client
