"""Offline proof that a thin source set never starts the script, and the new guards."""

from __future__ import annotations

import time
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.brief import DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE, validate_brief
from vp.db.models import Job, LedgerEntry
from vp.failures import FailureType, PipelineFailure
from vp.ledger.service import spend_by_stage
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.providers.m1_backend import apply_search_tool
from vp.source_gate import (
    extract_source_claims,
    needs_one_shorten,
    review_script_claims,
    same_wire_body,
    sourced_material_failure,
    write_char_budget,
)
from vp.stages import call_with_timeout
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]
WIRE = (
    "The central bank raised the policy rate by 200 basis points on Monday "
    "after inflation stayed above the published target for a third month."
)


def _source(
    *,
    url: str,
    identifier: str,
    excerpt: str,
    publication_date: str | None = "2026-09-01",
    digest: str | None = None,
) -> dict[str, Any]:
    return {
        "url": url,
        "identifier": identifier,
        "title": identifier,
        "publisher": "desk",
        "content_sha256": digest or identifier,
        "publication_date": publication_date,
        "excerpt": excerpt,
        "status": "verified",
    }


def test_one_source_is_not_enough_for_news() -> None:
    message = sourced_material_failure(
        [_source(url="https://alpha.example/a", identifier="a", excerpt="Alpha desk only.")],
        script_style="news",
        time_sensitive=False,
    )
    assert message == "not enough sourced material"


def test_same_publisher_counts_as_one_source() -> None:
    sources = [
        _source(url="https://alpha.example/one", identifier="a", excerpt="First page."),
        _source(url="https://www.alpha.example/two", identifier="b", excerpt="Second page."),
    ]
    assert (
        sourced_material_failure(sources, script_style="explainer", time_sensitive=False)
        == "not enough sourced material"
    )


def test_duplicate_wire_copy_counts_as_one_source() -> None:
    other = WIRE + " Officials said the move was expected by the market."
    assert same_wire_body(WIRE, other)
    sources = [
        _source(url="https://alpha.example/a", identifier="a", excerpt=WIRE),
        _source(url="https://beta.example/b", identifier="b", excerpt=other),
    ]
    assert (
        sourced_material_failure(sources, script_style="news", time_sensitive=False)
        == "not enough sourced material"
    )


def test_url_only_date_does_not_confirm_a_time_sensitive_brief() -> None:
    sources = [
        _source(url="https://alpha.example/a", identifier="a", excerpt="Desk one."),
        _source(
            url="https://beta.example/b",
            identifier="b",
            excerpt="Desk two.",
            publication_date=None,
        ),
    ]
    sources[1]["inferred_publication_date"] = "2026-09-01"
    assert (
        sourced_material_failure(sources, script_style="news", time_sensitive=True)
        == "not enough sourced material"
    )
    assert sourced_material_failure(sources, script_style="news", time_sensitive=False) is None


def test_two_independent_dated_sources_pass() -> None:
    sources = [
        _source(url="https://alpha.example/a", identifier="a", excerpt="Desk one account."),
        _source(url="https://beta.example/b", identifier="b", excerpt="Desk two account."),
    ]
    assert sourced_material_failure(sources, script_style="news", time_sensitive=True) is None
    claims = extract_source_claims(sources)
    assert [item["claim_id"] for item in claims] == ["claim_1", "claim_2"]
    assert claims[0]["quote"]


def test_marketing_does_not_need_two_web_sources() -> None:
    assert (
        sourced_material_failure(
            [_source(url="https://alpha.example/a", identifier="a", excerpt="One offer.")],
            script_style="marketing",
            time_sensitive=True,
        )
        is None
    )


def test_claim_review_never_supports_by_id_and_checks_questions() -> None:
    claims = extract_source_claims(
        [
            _source(url="https://alpha.example/a", identifier="src_a", excerpt="Desk one account."),
            _source(url="https://beta.example/b", identifier="src_b", excerpt="Desk two account."),
        ]
    )
    reviewed = review_script_claims(
        {
            "source_claims": claims,
            "segments": [
                {"segment_id": "s1", "text": "The rate changed.", "claim_id": "claim_1"},
                {"segment_id": "s2", "text": "What happens next?", "claim_id": ""},
                {"segment_id": "s3", "text": "A number nobody saved.", "claim_id": "missing"},
            ],
        },
        [],
    )
    assert reviewed is not None
    assert [row["status"] for row in reviewed] == ["unchecked", "unchecked", "unsupported"]
    assert review_script_claims({"segments": [{"text": "old script"}]}, []) is None


def test_write_budget_is_ninety_percent_and_shorten_runs_once() -> None:
    assert write_char_budget(1000) == 900
    assert needs_one_shorten(1001, 1000, already_shortened=False) is True
    assert needs_one_shorten(1001, 1000, already_shortened=True) is False
    assert needs_one_shorten(900, 1000, already_shortened=False) is False


def test_marketing_evidence_does_not_attach_a_search_tool() -> None:
    body: dict[str, Any] = {"contents": []}
    apply_search_tool(body, provider="gemini", allow_search=False)
    assert "tools" not in body
    apply_search_tool(body, provider="gemini", allow_search=True)
    assert body["tools"] == [{"google_search": {}}]
    openai: dict[str, Any] = {}
    apply_search_tool(openai, provider="openai", allow_search=False)
    assert "tools" not in openai


def test_text_stage_timeout_names_the_stage_and_the_limit() -> None:
    with pytest.raises(PipelineFailure) as caught:
        call_with_timeout(lambda: time.sleep(2), 0.05, "script")
    assert caught.value.failure_type == FailureType.POLICY_BLOCKED
    assert "script" in caught.value.message
    assert "0.05s" in caught.value.message


def test_spend_rows_include_a_stage_that_failed(session) -> None:
    session.add(
        Job(
            id="job_spend",
            tenant_id="t",
            title="spend",
            state="running",
            format="long_form",
            language="en",
            stack_profile="offline_fake",
            style_profile="",
            resolved_targets_hash="",
            stack_profile_hash="",
            style_profile_hash="",
        )
    )
    session.add(
        LedgerEntry(
            id="led_ok",
            tenant_id="t",
            job_id="job_spend",
            provider_id="openai",
            idempotency_key="ok",
            state="SETTLED",
            currency="USD",
            estimated_minor=4,
            settled_minor=4,
            stage="research",
            day=date(2026, 12, 11),
        )
    )
    session.add(
        LedgerEntry(
            id="led_fail",
            tenant_id="t",
            job_id="job_spend",
            provider_id="openai",
            idempotency_key="fail",
            state="FAILED",
            currency="USD",
            estimated_minor=6,
            settled_minor=0,
            stage="script",
            day=date(2026, 12, 11),
        )
    )
    session.flush()
    report = spend_by_stage(session, "job_spend")
    assert report["total_minor"] == 10
    by_stage = {row["stage"]: row for row in report["stages"]}
    assert by_stage["research"]["minor"] == 4
    assert by_stage["script"]["minor"] == 6
    assert by_stage["script"]["calls"] == 1


def test_thin_research_never_reaches_the_script_adapter(
    session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from vp.adapters.builtins.text_adapters import _result

    brief_path = ROOT / "examples" / "m1" / "news_urdu.yaml"
    data = yaml.safe_load(brief_path.read_text(encoding="utf-8"))
    check = validate_brief(data)
    called = {"script": 0}
    fake_research = BUILTIN_ADAPTERS["fake_research"]

    def one_source(self, request):
        payload = {
            "sources": [
                {
                    "url": "https://alpha.example/only",
                    "identifier": "only",
                    "retrieved_at": "2026-09-21T00:00:00+00:00",
                    "title": "One desk",
                    "publisher": "alpha.example",
                    "content_sha256": "only",
                    "publication_date": "2026-09-01",
                    "excerpt": "A single desk filed this story.",
                    "status": "verified",
                }
            ]
        }
        art = self.ctx.write_artifact(
            json.dumps(payload).encode("utf-8"),
            media_type="application/json",
            adapter_id="fake_research",
            adapter_version="1.0.0",
        )
        return _result(
            request,
            self.ctx,
            adapter_id="fake_research",
            version="1.0.0",
            artifacts=[art],
        )

    monkeypatch.setattr(fake_research, "execute", one_source)
    fake_script = BUILTIN_ADAPTERS["fake_script"]

    def spy_script(self, request):
        called["script"] += 1
        raise AssertionError("script adapter must not run")

    monkeypatch.setattr(fake_script, "execute", spy_script)
    registry = AdapterRegistry()
    for cls in BUILTIN_ADAPTERS.values():
        registry.register(cls.manifest(), cls)
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    pipeline = OfflinePipeline(
        session,
        registry,
        store.objects,
        PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config" / "fonts"),
    )
    edit_style = DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE["news"]
    brief = {
        "topic": data["topic"],
        "language": data["language"],
        "format": data["format"],
        "target_duration_s": data["target_duration_s"],
        "style_profile": edit_style,
        "synthetic_disclosure": True,
        "time_sensitive": True,
        "topic_category": data.get("topic_category"),
        "audience_region": data.get("audience_region", ""),
        **check.fields(),
    }
    with pytest.raises(PipelineFailure) as caught:
        pipeline.run(
            brief=brief,
            owner_inserts=[],
            style=load_style_profile(ROOT / "config" / "style_profiles" / f"{edit_style}.yaml"),
            auto_approve=False,
            render_shorts=False,
        )
    assert caught.value.message == "not enough sourced material"
    assert "only one independent source" in caught.value.detail["why"]
    assert called["script"] == 0
