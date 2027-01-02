"""The new script stage inside the pipeline. No network: every model reply is made here."""

from __future__ import annotations

import json
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from typing import Any, ClassVar

import httpx
import pytest
from tests.m1_helpers import make_ctx

import vp.pipeline as pipeline_module
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.builtins.text_adapters import FakeResearch, FakeShotPlanner
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    BriefNormalizationRequest,
    EvidenceReviewRequest,
    ScriptWritingRequest,
)
from vp.db.base import Base
from vp.db.session import make_engine, session_scope
from vp.domain.timeline import Timeline
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.ledger import shared
from vp.media.graphics import GraphicsError
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.providers import PROVIDER_ADAPTERS
from vp.providers import m1_backend as backend
from vp.scripting.adapters import (
    ScriptStage,
    ScriptStageEvidence,
    ScriptStagePlan,
    new_stage_is_on,
)
from vp.storage import FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "p1": "A clay pot has tiny holes. Water leaves through them. After five hours the water was "
    "9 degrees cooler than the air.",
    "p2": "In humid air the effect is weak. A glazed pot does not cool water at all.",
}
REQUEST = (
    "Please explain to families in Punjab why the water in a simple clay pot stays cool in the "
    "summer even though nobody ever puts ice in it"
)
SPOKEN = [
    ("Look closely at this old pot in the corner of the kitchen.", []),
    ("Its wall is full of tiny holes, and water leaves through them.", ["w1"]),
    ("After five hours the water inside was 9 degrees cooler.", ["w2"]),
    ("A glazed pot does not cool the water at all.", ["w3"]),
    ("Which one is standing in your own kitchen today?", []),
]
Reply = Callable[[str, str], dict[str, Any]]


def _reply(system: str, user: str) -> dict[str, Any]:
    """Both companies in one place: an honest writer and an honest checker."""
    if system.startswith("A client asks"):
        return {
            "audience": "families",
            "promise": "you will know why",
            "tone": "warm",
            "questions": ["Why does a clay pot cool water?", "When does it fail?", "What else?"],
            "assumptions": ["The video is for families"],
        }
    if system.startswith("Read the saved pages"):
        return {
            "cards": [
                {"fact": "Holes", "quote": "A clay pot has tiny holes.", "source_id": "p1"},
                {
                    "fact": "9 degrees cooler",
                    "quote": "After five hours the water was 9 degrees cooler than the air.",
                    "source_id": "p1",
                },
                {
                    "fact": "Glazed pots do not cool",
                    "quote": "A glazed pot does not cool water at all.",
                    "source_id": "p2",
                },
            ]
        }
    if system.startswith("Write three clearly different"):
        opening = {"title": "The pot without ice", "spoken_line": "Look", "first_picture": "Pot"}
        return {"openings": [{**opening, "screen_text": "No ice inside"}]}
    if system.startswith("Write the whole script"):
        return {"sentences": [{"text": t, "cards": c, "importance": 5} for t, c in SPOKEN]}
    if system.startswith("You are a strict fact checker"):
        cards = dict(SPOKEN)
        lines = user.split("Script items:\n", 1)[1].splitlines()
        items = [(line[1:].split("] ", 1)) for line in lines]
        return {
            "items": [
                {
                    "id": item_id,
                    "verdict": "supported" if cards.get(text) else "no_fact",
                    "cards": cards.get(text, []),
                }
                for item_id, text in items
            ]
        }
    return {"items": []}


# --- The switch ---------------------------------------------------------------------------


def test_the_new_stage_is_off_unless_the_operator_turns_it_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VP_SCRIPT_STAGE", raising=False)
    assert new_stage_is_on() is False
    monkeypatch.setenv("VP_SCRIPT_STAGE", "old")
    assert new_stage_is_on() is False
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    assert new_stage_is_on() is True
    monkeypatch.setenv("VP_SCRIPT_STAGE", "yes")
    with pytest.raises(PipelineFailure, match="VP_SCRIPT_STAGE"):
        new_stage_is_on()


# --- The whole pipeline -------------------------------------------------------------------


class _PageResearch(FakeResearch):
    asked: ClassVar[list[tuple[str, ...]]] = []

    def execute(self, request: Any) -> dict[str, Any]:
        _PageResearch.asked.append(request.queries)
        assert self.ctx is not None
        sources = [
            {
                "url": f"https://{name}.example/pots",
                "identifier": name,
                "retrieved_at": "2026-12-28T00:00:00+00:00",
                "title": f"Page {name}",
                "publisher": f"{name}.example",
                "content_sha256": sha256_hex(text.encode()),
                "publication_date": "2026-05-12",
                "excerpt": text,
                "status": "verified",
            }
            for name, text in PAGES.items()
        ]
        art = self.ctx.write_artifact(
            json.dumps({"sources": sources}).encode("utf-8"),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return {
            "request_id": "r",
            "adapter_id": self.adapter_id,
            "adapter_version": self.version,
            "artifacts": [art],
        }


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    reply: Reply = _reply,
    approve: bool = False,
    seconds: int = 20,
    **brief: Any,
) -> tuple[Any, dict[str, Any], FilesystemObjectStore, list[tuple[str, str]]]:
    """One job through the offline profile. Returns report, approval 1 bundle, store, calls."""
    calls: list[tuple[str, str]] = []

    def answer(_c: Any, _b: str, _k: str, system: str, user: str, model: str, *_a: Any, **kw: Any):
        calls.append((kw["provider"], model))
        return json.dumps(reply(system, user), ensure_ascii=False), None

    monkeypatch.setattr(backend, "chat_completion", answer)
    monkeypatch.setattr(backend, "text_client", lambda _ctx, _provider: (None, "", ""))
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "fake_openai_key")
    monkeypatch.delenv("VP_M1_MODEL", raising=False)
    _PageResearch.asked = []
    registry = AdapterRegistry()
    for cls in {**BUILTIN_ADAPTERS, "fake_research": _PageResearch, **PROVIDER_ADAPTERS}.values():
        registry.register(cls.manifest(), cls)
    engine = make_engine(f"sqlite:///{(tmp_path / 'job.db').as_posix()}")
    Base.metadata.create_all(engine)
    store = FilesystemObjectStore(tmp_path / "objects")
    (tmp_path / "outputs").mkdir()
    with session_scope(engine) as session:
        report = OfflinePipeline(
            session, registry, store, PipelinePaths(tmp_path, tmp_path / "outputs")
        ).run(
            brief={
                "topic": REQUEST,
                "language": "en",
                "script_style": "explainer",
                "target_duration_s": seconds,
                **brief,
            },
            owner_inserts=[],
            style=load_style_profile(ROOT / "config" / "style_profiles" / "fast_explainer.yaml"),
            auto_approve=approve,
            stack_profile=load_stack_profile(ROOT / "config" / "profiles" / "offline_fake.yaml"),
        )
        bundle: dict[str, Any] = {}
        if not approve:
            saved = json.loads(store.get(f"checkpoints/{report.job_id}.json"))
            bundle = {**saved["approval1_bundle"], "_brief": saved["brief"]}
    return report, bundle, store, calls


def test_switched_off_the_pipeline_asks_the_old_adapters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("VP_SCRIPT_STAGE", raising=False)
    _, bundle, _, calls = _run(tmp_path, monkeypatch)
    assert calls == []
    assert _PageResearch.asked == [()]
    assert "opening_text" not in bundle
    assert "promised_duration_s" not in bundle["_brief"]


def test_switched_on_a_checked_script_reaches_approval_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    seen: list[str] = []

    def watch(system: str, user: str) -> dict[str, Any]:
        seen.append(user)
        return _reply(system, user)

    report, bundle, _, calls = _run(tmp_path, monkeypatch, reply=watch)
    assert report.status == "waiting_approval"
    assert bundle["title"] == "The pot without ice"
    assert bundle["opening_text"] == "No ice inside"
    assert bundle["has_unsupported_claims"] is False
    said = {row["statement"]: row for row in bundle["claim_map"]}
    assert set(said) == {text for text, _ in SPOKEN} | {"The pot without ice", "No ice inside"}
    cooler = said["After five hours the water inside was 9 degrees cooler."]
    assert (cooler["status"], cooler["source_url"]) == ("supported", "https://p1.example/pots")
    # The writer's company never checks its own script, and research asks the plan's questions.
    assert {provider for provider, _ in calls} == {"openai", "gemini"}
    assert _PageResearch.asked == [
        ("Why does a clay pot cool water?", "When does it fail?", "What else?")
    ]
    assert REQUEST in seen[0], "the client's whole request, not its first 80 characters"


def test_a_sentence_no_page_supports_never_reaches_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    lie = "Harvard proved that clay pots cure thirst."

    def with_a_lie(system: str, user: str) -> dict[str, Any]:
        data = _reply(system, user)
        if system.startswith("Write the whole script"):
            data["sentences"].insert(2, {"text": lie, "cards": ["w1"], "importance": 5})
        for item in data.get("items", []):
            if f"[{item['id']}] {lie}" in user:
                item.update(verdict="unsupported", cards=[])
        return data

    _, bundle, _, _ = _run(tmp_path, monkeypatch, reply=with_a_lie)
    statements = [row["statement"] for row in bundle["claim_map"]]
    assert lie not in statements
    assert SPOKEN[2][0] in statements


def test_a_short_script_is_shown_at_approval_and_sets_the_length(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    _, bundle, _, _ = _run(tmp_path, monkeypatch, seconds=60)
    # `vp approvals show` compares the script with this number, so it stays what was asked.
    assert bundle["_brief"]["target_duration_s"] == 60
    assert bundle["estimated_spoken_duration_s"] < 30
    assert 10 < bundle["promised_duration_s"] < 30
    assert bundle["_brief"]["promised_duration_s"] == bundle["promised_duration_s"]
    assert any("not 60" in warning for warning in bundle["warnings"])


def test_a_long_script_never_raises_the_length_that_was_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    _, bundle, _, _ = _run(tmp_path, monkeypatch, seconds=16)
    assert bundle["promised_duration_s"] <= 16
    assert bundle["_brief"]["target_duration_s"] == 16


@pytest.mark.parametrize("shows_the_person", [True, False])
def test_the_presenter_check_after_the_shot_plan_holds_for_the_new_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shows_the_person: bool
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    plan = FakeShotPlanner.execute

    def planned(self: FakeShotPlanner, request: Any) -> dict[str, Any]:
        # Without the person: the planner is told that stock footage is all there is.
        if not shows_the_person:
            params = {**request.params, "allowed_visual_sources": ["stock"]}
            request = request.model_copy(update={"params": params})
        return plan(self, request)

    monkeypatch.setattr(FakeShotPlanner, "execute", planned)
    calls_before_the_plan: list[int] = []

    def counted(system: str, user: str) -> dict[str, Any]:
        calls_before_the_plan.append(1)
        return _reply(system, user)

    if shows_the_person:
        report, bundle, _, _ = _run(tmp_path, monkeypatch, reply=counted, presenter="photo")
        assert report.status == "waiting_approval"
        assert bundle["title"] == "The pot without ice"
    else:
        with pytest.raises(PipelineFailure, match="no scene of the shot plan shows the person"):
            _run(tmp_path, monkeypatch, reply=counted, presenter="photo")
    assert calls_before_the_plan, "the script came from the new stage"


@pytest.mark.parametrize(("asked", "stops"), [(60, False), (20, False), (16, True)])
def test_the_voice_may_fill_the_asked_length_but_not_pass_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, asked: int, stops: bool
) -> None:
    """The script promises about 17 s and the offline voice needs about 20 s."""
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")

    class AfterTheVoice(Exception):
        pass

    def reached(*_a: Any, **_k: Any) -> None:
        raise AfterTheVoice

    monkeypatch.setattr(pipeline_module, "effective_timeline_duration", reached)
    expected = PipelineFailure if stops else AfterTheVoice
    with pytest.raises(expected, match="outside allowed tolerance" if stops else None):
        _run(tmp_path, monkeypatch, approve=True, seconds=asked)


def test_the_opening_text_reaches_the_finished_timeline_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    monkeypatch.setattr(pipeline_module, "find_browser", lambda: Path("browser"))
    built: list[dict[str, Any]] = []

    class Stop(Exception):
        pass

    def stop_before_rendering(self: Any, _ctx: Any, _t: str, _j: str, ref: Any, **_: Any) -> None:
        built.append(json.loads(self.store.get_bytes(ref.artifact_id)))
        raise Stop

    monkeypatch.setattr(OfflinePipeline, "_render", stop_before_rendering)
    with pytest.raises(Stop):
        _run(tmp_path, monkeypatch, approve=True)
    texts = Timeline.model_validate(built[0]).graphics_clips
    assert [clip.spec.text for clip in texts if clip.spec] == ["No ice inside"]
    assert texts[0].timeline_start_s == 0


# --- strict_checks: false -----------------------------------------------------------------


def test_relaxed_checks_do_not_let_a_refused_sentence_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")

    def refuse_all(system: str, user: str) -> dict[str, Any]:
        data = _reply(system, user)
        for item in data.get("items", []):
            item.update(verdict="unsupported", cards=[])
        return data

    with pytest.raises(PipelineFailure, match="could not write a script"):
        _run(tmp_path, monkeypatch, reply=refuse_all, strict_checks=False)


# --- The adapters, through the real HTTP client and the spend record -------------------------


def _ref(ctx: Any, data: dict[str, Any]) -> ArtifactRef:
    return ctx.write_artifact(json.dumps(data, ensure_ascii=False).encode("utf-8"))


def _http(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reply: Callable[[str, str, str], str]
) -> tuple[Any, list[tuple[str, int]]]:
    """A context whose two companies answer through httpx. Keeps host and booked cents."""
    sent: list[tuple[str, int]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append((str(request.url.host), shared.status(100_000, 100_000)["total_minor"]))
        if "contents" in body:
            system = body["systemInstruction"]["parts"][0]["text"]
            text = reply("gemini", system, body["contents"][0]["parts"][0]["text"])
            usage = {"promptTokenCount": 2000, "candidatesTokenCount": 400}
            candidates = [{"content": {"parts": [{"text": text}]}}]
            return httpx.Response(200, json={"candidates": candidates, "usageMetadata": usage})
        system, user = (m["content"] for m in body["messages"])
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": reply("openai", system, user)}}],
                "usage": {"prompt_tokens": 2000, "completion_tokens": 400},
            },
        )

    ctx = make_ctx(tmp_path, "run_stage", httpx.MockTransport(handler), monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "fake_openai_key")
    monkeypatch.setenv("GEMINI_API_KEY", "fake_gemini_key")
    monkeypatch.delenv("VP_M1_MODEL", raising=False)
    return ctx, sent


BRIEF = {
    "title": REQUEST[:80],
    "language": "en",
    "script_style": "explainer",
    "target_duration_s": 20,
}
PARAMS = {"request": REQUEST, "chars_per_second": 16.0, "time_sensitive": False}


def _both(company: str, system: str, user: str) -> str:
    return json.dumps(_reply(system, user), ensure_ascii=False)


def _write(ctx: Any, brief: dict[str, Any] | None = None) -> tuple[dict[str, Any], ArtifactRef]:
    ids = {"tenant_id": "tenant_default", "job_id": "job_stage"}
    saved = _ref(ctx, brief or BRIEF)
    plan = ScriptStagePlan(ctx).execute(
        BriefNormalizationRequest(raw_brief_ref=saved, params=PARAMS, **ids)
    )
    sources = [
        {
            "identifier": name,
            "url": f"https://{name}.example/pots",
            "title": name,
            "content": text,
            "status": "verified",
        }
        for name, text in PAGES.items()
    ]
    research = _ref(ctx, {"sources": sources})
    script = ScriptStage(ctx).execute(
        ScriptWritingRequest(
            brief_ref=saved,
            research_ref=research,
            params={**PARAMS, "plan_artifact_id": plan["artifacts"][0].artifact_id},
            **ids,
        )
    )
    return script, research


def _evidence(ctx: Any, script: ArtifactRef, research: ArtifactRef) -> dict[str, str]:
    result = ScriptStageEvidence(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_default",
            job_id="job_stage",
            claims_ref=script,
            sources_ref=research,
        )
    )
    return {entry.claim_id: f"{entry.status.value}: {entry.note}" for entry in result["claim_map"]}


def test_every_call_is_in_the_spend_record_before_it_is_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, sent = _http(tmp_path, monkeypatch, _both)
    script, research = _write(ctx)
    booked = [cents for _, cents in sent]
    assert booked[0] > 0
    assert all(later > earlier for earlier, later in pairwise(booked))
    assert {host for host, _ in sent} == {
        "api.openai.com",
        "generativelanguage.googleapis.com",
    }
    verdicts = _evidence(ctx, script["artifacts"][0], research)
    assert not any(v.startswith("unsupported") for v in verdicts.values())


def test_a_reply_that_is_not_json_gets_one_more_call_and_then_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, sent = _http(tmp_path, monkeypatch, lambda *_: "I would rather chat.")
    with pytest.raises(PipelineFailure) as stopped:
        _write(ctx)
    assert stopped.value.failure_type == FailureType.INTEGRITY_FAILED
    assert len(sent) == 2


def test_the_number_of_paid_calls_has_a_fixed_upper_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refused each time, the last polish fails as well, and the viewer gets lost each time."""
    stubborn = "Harvard proved that clay pots cure thirst."
    steps: list[str] = []

    def worst(company: str, system: str, user: str) -> str:
        steps.append(system[:28])
        data = _reply(system, user)
        if system.startswith("Write the whole script"):
            data["sentences"].insert(2, {"text": stubborn, "cards": ["w1"], "importance": 5})
        if system.startswith("Read this script aloud"):
            data = {"items": [{"id": "s01", "text": "Harvard loves this pot."}]}
        if system.startswith("You watch a video once"):
            data = {"items": [{"id": "s02", "reason": "why now?"}]}
        for item in data["items"] if system.startswith("You are a strict") else []:
            line = user.split(f"[{item['id']}] ", 1)[1].splitlines()[0]
            if "Harvard" in line:
                item.update(verdict="unsupported", cards=[])
        return json.dumps(data)

    ctx, sent = _http(tmp_path, monkeypatch, worst)
    _write(ctx)
    checks = sum(step.startswith("You are a strict") for step in steps)
    # First check, two repair rounds, one after deleting, one after reading aloud.
    # Since 2 January 2027 two for the script that is told once more, and one after its repair.
    assert checks == 7
    # One of them is the picture note. Since 1 January 2027 up to three are for the thread: the
    # look at the whole, the script written once more, and the look at the end.
    assert sum(step.startswith("You watch a video once") for step in steps) == 2
    assert sum(step.startswith("Write the whole script") for step in steps) == 3
    assert len(sent) == 20


def test_a_missing_second_key_stops_before_anything_is_paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, sent = _http(tmp_path, monkeypatch, _both)
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(PipelineFailure):
        _write(ctx)
    assert sent == []


@pytest.mark.parametrize(
    ("name", "value"), [("VP_M1_MODEL", "gpt-4o"), ("VP_M1_PROVIDER", "ollama")]
)
def test_a_setting_that_breaks_the_two_company_rule_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    ctx, sent = _http(tmp_path, monkeypatch, _both)
    monkeypatch.setenv(name, value)
    with pytest.raises(PipelineFailure, match="VP_M1"):
        _write(ctx)
    assert sent == []


@pytest.mark.parametrize("wrong", [{"script_style": ""}, {"target_duration_s": 900}])
def test_a_brief_the_stage_cannot_do_is_refused_before_paying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, wrong: dict[str, Any]
) -> None:
    ctx, sent = _http(tmp_path, monkeypatch, _both)
    with pytest.raises(PipelineFailure) as stopped:
        _write(ctx, {**BRIEF, **wrong})
    assert stopped.value.failure_type == FailureType.USER_INPUT
    assert sent == []


def _changed(script: dict[str, Any], change: str) -> dict[str, Any]:
    line = script["segments"][1]["sentences"][0]
    if change == "a word changed after the check":
        script["segments"][1]["text"] = script["segments"][1]["text"].replace("tiny", "huge")
        line["text"] = line["text"].replace("tiny", "huge")
    elif change == "no verdict":
        script["verdicts"] = [v for v in script["verdicts"] if v["item_id"] != "s02"]
    elif change == "quote not on the page":
        for card in script["cards"]:
            card["quote"] = f"Experts say: {card['quote']}"
    elif change == "invented screen text":
        script["opening_text"] = "Doctors love it"
    return script


@pytest.mark.parametrize(
    ("change", "item"),
    [
        ("a word changed after the check", "s02"),
        ("no verdict", "s02"),
        ("quote not on the page", "s02"),
        ("invented screen text", "screen"),
    ],
)
def test_the_last_look_refuses_what_was_not_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str, item: str
) -> None:
    ctx, _ = _http(tmp_path, monkeypatch, _both)
    script, research = _write(ctx)
    saved = json.loads(ctx.read_bytes(script["artifacts"][0].artifact_id))
    verdicts = _evidence(ctx, _ref(ctx, _changed(saved, change)), research)
    assert verdicts[item].startswith("unsupported")


def test_spoken_text_that_differs_from_the_checked_sentences_stops_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, _ = _http(tmp_path, monkeypatch, _both)
    script, research = _write(ctx)
    saved = json.loads(ctx.read_bytes(script["artifacts"][0].artifact_id))
    saved["segments"][1]["text"] += " Harvard proved it."
    with pytest.raises(PipelineFailure, match="differs from its checked sentences"):
        _evidence(ctx, _ref(ctx, saved), research)


def test_without_a_browser_the_opening_text_is_left_out_and_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing() -> Path:
        raise GraphicsError("Install Google Chrome")

    monkeypatch.setattr(pipeline_module, "find_browser", missing)
    report = pipeline_module.PipelineReport(job_id="j")
    plan = ArtifactRef(
        artifact_id="a",
        tenant_id="t",
        object_key="t/a",
        sha256="0" * 64,
        media_type="application/json",
        schema_version="1",
        size_bytes=1,
        synthetic=True,
    )
    same = OfflinePipeline._with_opening_text(None, None, report, plan, "No ice inside")  # type: ignore[arg-type]
    assert same is plan
    assert "No ice inside" in report.warnings[0]


# --- One key for both companies -------------------------------------------------------------


def _through_openrouter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, writer: str) -> Any:
    used: list[tuple[str, str, list[str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        system, user = (m["content"] for m in body["messages"])
        used.append((system[:28], body["model"], body["provider"]["only"]))
        text = json.dumps(_reply(system, user), ensure_ascii=False)
        choices = [{"message": {"content": text}}]
        return httpx.Response(
            200, json={"model": body["model"], "choices": choices, "usage": {"cost": 0.001}}
        )

    ctx = make_ctx(tmp_path, "run_stage", httpx.MockTransport(handler), monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    monkeypatch.setenv("VP_M1_MODEL", writer)
    monkeypatch.setenv("VP_STORYTELLER", "")  # the way in which text_model writes everything
    return ctx, used


def test_one_openrouter_key_gives_a_writer_and_a_checker_from_two_makers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, used = _through_openrouter(tmp_path, monkeypatch, "openai/gpt-6.2-sol")
    script, research = _write(ctx)
    verdicts = _evidence(ctx, script["artifacts"][0], research)
    assert not any(v.startswith("unsupported") for v in verdicts.values())
    by_step = {step: (model, only) for step, model, only in used}
    assert by_step["Write the whole script as sp"] == ("openai/gpt-6.2-sol", ["openai"])
    assert by_step["Read the saved pages and col"] == ("openai/gpt-6-luna", ["openai"])
    checker = ("anthropic/claude-haiku-5.5", ["anthropic"])
    assert by_step["You are a strict fact checke"] == checker


@pytest.mark.parametrize("writer", ["", "anthropic/claude-haiku-5.5"])
def test_the_same_maker_may_not_write_and_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, writer: str
) -> None:
    ctx, used = _through_openrouter(tmp_path, monkeypatch, writer)
    with pytest.raises(PipelineFailure, match="another company"):
        _write(ctx)
    assert used == []
