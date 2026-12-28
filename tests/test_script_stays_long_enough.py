"""A script that lost refused sentences is long enough again, or the run stops unpaid.

The rehearsal of the first test video (28 Dec 2026) cut four refused sentences.
533 characters were left where 689 were needed, the voice was paid for, and only
then the run stopped: 40.7 seconds instead of at least 51. The writer now gets one
more try, everything it writes is checked, and without success nothing is recorded.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.manifest import AdapterManifest, LicenceInfo
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import CONTRACT_SCHEMA_VERSION, Capability
from vp.contracts.capabilities import ClaimMapEntry, ClaimStatus
from vp.db.base import Base
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.failures import PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import CapabilityBinding, load_stack_profile
from vp.profiles.style_profile import StyleProfile
from vp.storage import FilesystemObjectStore

PROFILE = Path(__file__).resolve().parents[1] / "config" / "profiles" / "offline_fake.yaml"


def good(number: int) -> str:
    return f"Sentence {number:02d} says only what the saved source says about ports."


def bad(number: int) -> str:
    return f"Refused {number:02d} claims a thing that no saved source says at all."


GOOD = [good(n) for n in range(1, 30)]


class _Run:
    """The whole path to approval 1, with a writer and a fact checker of our own."""

    def __init__(self, tmp_path: Path, drafts: list[list[str]], **brief: Any) -> None:
        self.asked: list[dict[str, Any]] = []
        self.checked: list[tuple[int, str]] = []
        self.voices = 0
        self.store = FilesystemObjectStore(tmp_path / "objects")
        run = self

        def write(ctx: Any, req: Any) -> dict[str, Any]:
            run.asked.append(dict(req.params))
            draft = drafts[min(len(run.asked), len(drafts)) - 1]
            segments = [
                {"segment_id": f"seg_{i}", "text": text, "source_ids": ["src_1"]}
                for i, text in enumerate(draft)
            ]
            return run._answer(ctx, "own_script", {"segments": segments})

        def check(ctx: Any, req: Any) -> dict[str, Any]:
            data = json.loads(ctx.read_bytes(req.claims_ref.artifact_id).decode("utf-8"))
            texts = [s["text"] for s in data["segments"]]
            run.checked.append((req.repair_attempt, " ".join(texts)))
            claims = [
                ClaimMapEntry(
                    claim_id=f"c{i}",
                    statement=text,
                    status=ClaimStatus.UNSUPPORTED
                    if text.startswith("Refused")
                    else ClaimStatus.SUPPORTED,
                )
                for i, text in enumerate(texts)
            ]
            body = {"claim_map": [c.model_dump(mode="json") for c in claims]}
            return {**run._answer(ctx, "own_check", body), "claim_map": claims}

        registry = AdapterRegistry()
        for cls in BUILTIN_ADAPTERS.values():
            registry.register(cls.manifest(), cls)
        voice = BUILTIN_ADAPTERS["fake_voice"]
        speak = voice.execute

        def counted(adapter: Any, request: Any) -> Any:
            run.voices += 1
            return speak(adapter, request)

        self.voice, self.counted = voice, counted
        for name, capability, work in (
            ("own_script", Capability.SCRIPT_WRITING, write),
            ("own_check", Capability.EVIDENCE_REVIEW, check),
        ):
            registry.register(self._manifest(name, capability), self._adapter(work))
        profile = load_stack_profile(PROFILE)
        bindings = {
            **profile.bindings,
            "script_writing": CapabilityBinding(adapter="own_script", version="*"),
            "evidence_review": CapabilityBinding(adapter="own_check", version="*"),
        }
        self.profile = profile.model_copy(update={"bindings": bindings})
        self.registry, self.work = registry, tmp_path
        self.brief = {
            "topic": "ports",
            "language": "en",
            "target_duration_s": 60,
            "script_style": "news",
            **brief,
        }

    @staticmethod
    def _manifest(name: str, capability: Capability) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=name,
            version="1.0.0",
            capability=capability,
            supported_contract_versions=(CONTRACT_SCHEMA_VERSION,),
            licences=LicenceInfo(code="MIT", commercial_use_status="cleared"),
            deterministic=True,
        )

    @staticmethod
    def _adapter(work: Any) -> Any:
        class Own:
            def __init__(self, ctx: Any = None) -> None:
                self.ctx = ctx

            def execute(self, request: Any) -> dict[str, Any]:
                return work(self.ctx, request)

        return Own

    @staticmethod
    def _answer(ctx: Any, name: str, body: dict[str, Any]) -> dict[str, Any]:
        artifact = ctx.write_artifact(
            json.dumps(body).encode("utf-8"),
            media_type="application/json; charset=utf-8",
            adapter_id=name,
            adapter_version="1.0.0",
        )
        return {
            "contract_version": "1",
            "request_id": f"req_{name}",
            "artifacts": [artifact],
            "metrics": (),
            "adapter_id": name,
            "adapter_version": "1.0.0",
        }

    def go(self, monkeypatch: pytest.MonkeyPatch, *, auto_approve: bool = False) -> Any:
        monkeypatch.setattr(self.voice, "execute", self.counted)
        engine = make_engine(f"sqlite:///{(self.work / 'job.db').as_posix()}")
        Base.metadata.create_all(engine)
        with session_scope(engine) as session:
            session.add(
                Job(id="job_length", tenant_id="tenant_default", state="created", language="en")
            )
        with session_scope(engine) as session:
            return OfflinePipeline(
                session, self.registry, self.store, PipelinePaths(work_dir=self.work)
            ).run(
                brief=self.brief,
                owner_inserts=[],
                style=StyleProfile(name="test"),
                auto_approve=auto_approve,
                existing_job_id="job_length",
                stack_profile=self.profile,
            )

    def spoken(self) -> str:
        saved = json.loads(self.store.get("checkpoints/job_length.json").decode("utf-8"))
        script = json.loads(self.store.get(saved["script_ref"]["object_key"]).decode("utf-8"))
        return " ".join(s["text"] for s in script["segments"])


CUT = [*GOOD[:8], *(bad(n) for n in range(1, 7))]  # 8 good sentences are too few


def test_the_writer_gets_one_more_try_and_the_result_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Run(tmp_path, [CUT, CUT, GOOD[:14]])
    assert run.go(monkeypatch).status == "waiting_approval"
    assert len(run.asked) == 3, "the draft, the repair, and one more try"
    note = run.asked[2]["repair_instruction"]
    assert bad(1) in note and good(1) in note, "it knows what was refused and what is left"
    assert run.checked[-1] == (3, " ".join(GOOD[:14]))
    assert run.spoken() == run.checked[-1][1], "only checked words are spoken"


def test_a_refused_sentence_in_the_longer_script_goes_and_the_rest_is_checked_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Run(tmp_path, [CUT, CUT, [*GOOD[:14], bad(7)]])
    assert run.go(monkeypatch).status == "waiting_approval"
    assert run.checked[-1] == (4, " ".join(GOOD[:14]))
    assert run.spoken() == run.checked[-1][1]


@pytest.mark.parametrize("third", [CUT, GOOD[:9]])
def test_still_too_short_stops_before_the_voice_is_paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, third: list[str]
) -> None:
    run = _Run(tmp_path, [CUT, CUT, third])
    with pytest.raises(PipelineFailure, match="SCRIPT_TOO_SHORT"):
        run.go(monkeypatch, auto_approve=True)
    assert len(run.asked) == 3, "never a second extra try"
    assert run.voices == 0


def test_a_script_that_is_still_long_enough_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = [*GOOD[:14], bad(1)]
    run = _Run(tmp_path, [draft, draft])
    assert run.go(monkeypatch).status == "waiting_approval"
    assert len(run.asked) == 2
    assert run.spoken() == " ".join(GOOD[:14])
