"""A script gets better by itself, and what was good and true stays.

The first test video (28 December 2026) stopped before the voice. One small sentence was
refused, the writer rewrote everything, good parts were cut for length, the editor said no,
and nobody used the editor's reasons. Every reply in these tests is made here.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from tests.m1_helpers import make_ctx
from tests.script_eval import script_part
from tests.test_script_stays_long_enough import GOOD, _Run, bad

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.contracts.base import Capability
from vp.contracts.capabilities import (
    ClaimStatus,
    ScriptReviewRequest,
    ScriptSegment,
    ScriptWritingRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.profiles.stack_profile import CapabilityBinding
from vp.providers.ollama import (
    OllamaCloudScript,
    OllamaCloudScriptReview,
    drop_unsupported_clauses,
    trim_segments_to_max_chars,
)
from vp.script_repair import (
    IMPROVE_ROUNDS,
    improvement_note,
    keep_what_passed,
    search_queries,
    useful_sources,
)

DRAFT, BETTER, LAST = GOOD[:14], GOOD[10:24], GOOD[14:28]
PAGES = {
    "src_1": "Harbour masters open the gates at dawn and count every arriving vessel by hand.",
    "src_2": "Dock workers unload containers with cranes while customs officers inspect papers.",
    "cited": "A shipping almanac lists yearly tonnage, berth depth and pilot rules for captains.",
    "sermon": "The preacher explains patience, gratitude and how parents should raise children.",
}
REASON = "The third part is announced and stays empty."


class _Edited(_Run):
    """The run of the length tests, with an editor and a library of our own."""

    def __init__(
        self,
        tmp_path: Path,
        drafts: list[list[str]],
        says_yes: Callable[[str], bool] = lambda text: True,
        fails: dict[int, FailureType] | None = None,
    ) -> None:
        super().__init__(tmp_path, drafts)
        self.read: list[str] = []
        self.topics: list[str] = []
        self.searched: list[tuple[str, ...]] = []
        self.pages: dict[str, list[list[str]]] = {"writer": [], "checker": []}
        run, bindings = self, dict(self.profile.bindings)

        def review(ctx: Any, req: Any) -> dict[str, Any]:
            data = json.loads(ctx.read_bytes(req.script_ref.artifact_id).decode("utf-8"))
            text = " ".join(s["text"] for s in data["segments"])
            run.read.append(text)
            run.topics.append(req.topic)
            yes = says_yes(text)
            body = {
                "approved": yes,
                "verdict": "approve" if yes else "reject",
                "reasons": () if yes else (REASON,),
                "rubric_scores": {"structure": 9.0 if yes else 4.0},
                "script_sha256": req.script_ref.sha256,
            }
            return {**run._answer(ctx, "own_review", body), **body}

        def search(ctx: Any, req: Any) -> dict[str, Any]:
            again = bool(req.is_supplemental)
            if again:
                run.searched.append(req.queries)
            names = ["cited", "sermon"] if again else ["src_1", "src_2"]
            sources = [
                {
                    "url": f"https://{name.replace('_', '')}.example/page",
                    "identifier": name,
                    "retrieved_at": "2026-12-28T00:00:00+00:00",
                    "title": name,
                    "publisher": f"{name}.example",
                    "content_sha256": sha256_hex(PAGES[name].encode()),
                    "excerpt": PAGES[name],
                    "status": "verified",
                }
                for name in names
            ]
            return {**run._answer(ctx, "own_search", {"sources": sources}), "sources": sources}

        for name, binding, capability, work in (
            ("own_review", "script_review", Capability.SCRIPT_REVIEW, review),
            ("own_search", "research", Capability.RESEARCH, search),
        ):
            self.registry.register(self._manifest(name, capability), self._adapter(work))
            bindings[binding] = CapabilityBinding(adapter=name, version="*")
        for name, reader in (("own_script", "writer"), ("own_check", "checker")):
            adapter = self.registry.get(name).factory
            work = adapter.execute

            def noted(own: Any, req: Any, work: Any = work, reader: str = reader) -> Any:
                ref = req.research_ref if reader == "writer" else req.sources_ref
                saved = json.loads(own.ctx.read_bytes(ref.artifact_id).decode("utf-8"))
                run.pages[reader].append([s["identifier"] for s in saved["sources"]])
                if reader == "writer" and (failure := (fails or {}).get(len(run.asked) + 1)):
                    run.asked.append(dict(req.params))
                    raise PipelineFailure(failure, "the writer stopped here", {})
                return work(own, req)

            adapter.execute = noted
        self.profile = self.profile.model_copy(update={"bindings": bindings})


def text_of(draft: list[str]) -> str:
    return " ".join(draft)


def test_the_editors_reasons_go_back_to_the_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Edited(tmp_path, [DRAFT, BETTER], lambda text: text == text_of(BETTER))
    assert run.go(monkeypatch).status == "waiting_approval"
    note = run.asked[1]["repair_instruction"]
    assert REASON in note and "structure 4/10" in note
    assert "ports" in note and GOOD[0] in note, "it knows the topic and the current script"
    assert run.read == [text_of(DRAFT), text_of(BETTER)]
    assert run.topics == ["ports", "ports"], "the editor knows what the client asked for"
    assert run.spoken() == run.checked[-1][1] == text_of(BETTER), "only checked words are spoken"


def test_the_editor_has_the_last_word_and_the_rounds_are_limited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Edited(tmp_path, [DRAFT, BETTER, LAST, DRAFT], lambda text: False)
    with pytest.raises(PipelineFailure, match="Editorial script review rejected") as stop:
        run.go(monkeypatch, auto_approve=True)
    assert REASON in stop.value.message
    assert len(run.read) == len(run.asked) == 1 + IMPROVE_ROUNDS
    assert run.voices == 0


def test_a_false_sentence_in_the_better_script_never_gets_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Edited(tmp_path, [DRAFT, [*BETTER, bad(1)]], lambda text: text != text_of(DRAFT))
    assert run.go(monkeypatch).status == "waiting_approval"
    assert run.read[-1] == run.checked[-1][1] == run.spoken() == text_of(BETTER)
    assert not any("Refused" in text for text in run.read)


@pytest.mark.parametrize(
    ("useless", "why"),
    [
        ([bad(n) for n in range(1, 15)], "the fact check refused it"),
        (GOOD[:20], "at most 960 fit"),
        (DRAFT, "nothing was changed"),
    ],
    ids=["refused", "too long", "unchanged"],
)
def test_a_draft_that_cannot_be_used_does_not_reach_the_editor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, useless: list[str], why: str
) -> None:
    run = _Edited(tmp_path, [DRAFT, useless, BETTER], lambda text: text == text_of(BETTER))
    assert run.go(monkeypatch).status == "waiting_approval"
    assert run.read == [text_of(DRAFT), text_of(BETTER)]
    assert why in run.asked[2]["repair_instruction"], "the second try knows what went wrong"


def test_a_writer_that_fails_costs_one_round_but_a_spending_limit_stops_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    yes = lambda text: text == text_of(BETTER)  # noqa: E731
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    run = _Edited(tmp_path / "a", [DRAFT, BETTER, BETTER], yes, {2: FailureType.INTEGRITY_FAILED})
    assert run.go(monkeypatch).status == "waiting_approval"
    assert "the writer stopped here" in run.asked[2]["repair_instruction"]

    run = _Edited(tmp_path / "b", [DRAFT, BETTER], yes, {2: FailureType.BUDGET_BLOCKED})
    with pytest.raises(PipelineFailure) as stop:
        run.go(monkeypatch)
    assert stop.value.failure_type == FailureType.BUDGET_BLOCKED
    assert len(run.asked) == 2


def test_one_refused_sentence_does_not_cost_the_rest_of_the_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = [*GOOD[:5], bad(1), *GOOD[5:13]]
    rewritten = [f"Written again {n:02d} without any need, but true." for n in range(14)]
    run = _Edited(tmp_path, [draft, rewritten])
    assert run.go(monkeypatch).status == "waiting_approval"
    assert run.spoken() == text_of([*GOOD[:5], rewritten[5], *GOOD[5:13]])
    assert run.checked[-1][1] == run.spoken()


def test_a_repair_that_makes_it_worse_is_thrown_away(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = [bad(1), *GOOD[:14]]
    # The checker reads two false sentences in the new first part.
    worse = [f"{bad(2)} {bad(3)}", *GOOD[:14]]
    run = _Edited(tmp_path, [draft, worse])
    check = run.registry.get("own_check").factory
    work = check.execute

    def two(own: Any, req: Any) -> Any:
        answer = work(own, req)
        first = answer["claim_map"][0]
        if bad(3) in first.statement:
            parts = [first.model_copy(update={"statement": bad(n)}) for n in (2, 3)]
            answer["claim_map"] = [*parts, *answer["claim_map"][1:]]
        return answer

    monkeypatch.setattr(check, "execute", two)
    assert run.go(monkeypatch).status == "waiting_approval"
    assert run.spoken() == run.checked[-1][1] == text_of(GOOD[:14])


@pytest.mark.parametrize("way", ["too long", "worse", "unusable", "said again", "after a no"])
def test_a_refused_sentence_never_comes_back_when_the_checker_changes_its_mind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, way: str
) -> None:
    """Whatever later checks say, only other words or a source bring it back."""
    draft = [*DRAFT, bad(1)]
    repair = {
        "too long": [*DRAFT, "Other words now, but far too many of them. " * 5],
        "worse": [*DRAFT, bad(2)],
        "said again": draft,
        "after a no": DRAFT,
    }.get(way, draft)
    fails = {2: FailureType.INTEGRITY_FAILED} if way == "unusable" else None
    yes = (lambda text: text != text_of(DRAFT)) if way == "after a no" else (lambda text: True)
    run = _Edited(tmp_path, [draft, repair, [*BETTER, bad(1)]], yes, fails)
    check = run.registry.get("own_check").factory
    work = check.execute

    def forgetful(own: Any, req: Any) -> Any:
        answer = work(own, req)
        if len(run.checked) > 2:  # the draft was refused twice; from now on all is well
            fine = {"status": ClaimStatus.SUPPORTED}
            answer["claim_map"] = [c.model_copy(update=fine) for c in answer["claim_map"]]
            if way == "worse" and len(run.checked) == 3:
                more = {"status": ClaimStatus.UNSUPPORTED, "statement": "Not in the script"}
                last = answer["claim_map"][-1]
                answer["claim_map"] += [last.model_copy(update=more)] * 2
        return answer

    monkeypatch.setattr(check, "execute", forgetful)
    assert run.go(monkeypatch).status == "waiting_approval"
    assert bad(1) not in run.spoken()
    assert all(bad(1) not in text for text in run.read)
    assert run.spoken() == run.checked[-1][1]
    saved = json.loads(run.store.get("checkpoints/job_length.json").decode("utf-8"))
    changes = saved["approval1_bundle"]["repaired_sentences"]
    assert any(bad(1) in change["before"] for change in changes), "approval 1 shows it"


def test_a_repair_that_nobody_can_use_costs_one_sentence_and_not_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Edited(tmp_path, [[*DRAFT, bad(1)]], fails={2: FailureType.INTEGRITY_FAILED})
    assert run.go(monkeypatch).status == "waiting_approval"
    assert run.spoken() == run.checked[-1][1] == text_of(DRAFT)


def test_the_second_search_knows_the_topic_and_its_useless_pages_stay_with_the_fact_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Edited(tmp_path, [[*GOOD[:13], bad(1)], GOOD[:14]])
    check = run.registry.get("own_check").factory
    work = check.execute

    def citing(own: Any, req: Any) -> Any:
        answer = work(own, req)
        if len(run.checked) > 1:
            cited = answer["claim_map"][0].model_copy(update={"source_ids": ("cited",)})
            answer["claim_map"] = [cited, *answer["claim_map"][1:]]
        return answer

    monkeypatch.setattr(check, "execute", citing)
    assert run.go(monkeypatch).status == "waiting_approval"
    assert all(query.startswith("ports: ") for query in run.searched[0])
    assert run.pages["writer"] == [["src_1", "src_2"], ["src_1", "src_2", "cited"]]
    assert run.pages["checker"][-1] == ["src_1", "src_2", "cited", "sermon"], (
        "a page that speaks against a sentence must never be hidden from the fact check"
    )


def test_the_words_are_planned_for_the_asked_length_at_most(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Edited(tmp_path, [DRAFT])
    run.go(monkeypatch)
    assert run.asked[0]["spoken_char_cap"] == 60 * 16
    assert run.asked[0]["max_spoken_chars"] < 60 * 16


# --- the small parts -----------------------------------------------------------


def _parts(*texts: str) -> list[dict[str, Any]]:
    return [{"segment_id": f"s{n}", "text": text} for n, text in enumerate(texts, start=1)]


def _claim(statement: str, **more: Any) -> SimpleNamespace:
    return SimpleNamespace(statement=statement, **more)


def test_keep_what_passed_changes_only_the_refused_part() -> None:
    before = _parts("Ports open early.", "The first step is training. It takes data.", "The end.")
    after = _parts("Rewritten.", "How does it learn? It takes data.", "Also rewritten.")
    refused = [_claim("The first step is training")]
    assert [s["text"] for s in keep_what_passed(before, after, refused)] == [
        "Ports open early.",
        "How does it learn? It takes data.",
        "The end.",
    ]
    # Too long now: the draft comes back, and the caller cuts the refused sentence.
    longer = _parts("", "How does it learn? It takes data, and then it takes a lot more.", "")
    assert keep_what_passed(before, longer, refused, longest=10) == before
    # Nobody knows where the refused sentence is, or the parts have no names: take the repair.
    assert keep_what_passed(before, after, [_claim("Something else")]) == after
    assert keep_what_passed([{"text": "a"}], after, refused) == after


def test_search_queries_name_the_topic_and_look_for_the_opposite() -> None:
    plain, against = search_queries("the impact of AI on society", ["Training comes first."])
    assert plain == "the impact of AI on society: Training comes first."
    assert against.startswith(plain) and "refuted" in against


def test_useful_sources_are_the_cited_ones_for_or_against() -> None:
    found = [{"identifier": name, "url": f"https://{name}.example"} for name in "abc"]
    verdicts = [
        _claim("x", source_ids=("a",)),
        _claim("y", source_ids=(), source_url="https://b.example"),
    ]
    assert [s["identifier"] for s in useful_sources(found, verdicts)] == ["a", "b"]


def test_the_note_is_bounded() -> None:
    note = improvement_note(
        topic="ports",
        reasons=["x" * 5_000] * 50,
        scores={},
        refused=[],
        limits=(0, 0, 0),
        script_json="{}",
    )
    assert len(note) < 5_000 and "Length:" not in note


def test_cutting_a_sentence_leaves_the_other_commas_alone() -> None:
    parts = _parts(
        "پہلا قدم تربیت ہے۔ اسے ڈیٹا، معلومات اور ہدایات دی جاتی ہیں۔",  # noqa: RUF001
        "صحت، تعلیم اور میڈیا۔",  # noqa: RUF001
    )
    for refused in ("پہلا قدم تربیت ہے۔", "پہلا قدم تربیت ہے"):  # noqa: RUF001
        kept = drop_unsupported_clauses(parts, [{"statement": refused}])
        assert [s["text"] for s in kept] == [
            "اسے ڈیٹا، معلومات اور ہدایات دی جاتی ہیں۔",  # noqa: RUF001
            "صحت، تعلیم اور میڈیا۔",  # noqa: RUF001
        ]


def test_the_fullest_part_gives_first_when_a_script_is_too_long() -> None:
    texts = ["Why?", "One. Two. Three. Four.", "Five. Six.", "Done."]
    kinds = ["hook", "narration", "narration", "narration"]
    parts = [
        ScriptSegment(segment_id=str(n), text=text, kind=kind)
        for n, (text, kind) in enumerate(zip(texts, kinds, strict=True))
    ]
    out = trim_segments_to_max_chars(parts, sum(map(len, texts)) - 10)
    assert [s.text for s in out] == ["Why?", "One. Two.", "Five. Six.", "Done."]


def test_the_closing_sentence_is_never_cut() -> None:
    parts = [
        ScriptSegment(segment_id="a", text="One point only.", kind="narration"),
        ScriptSegment(
            segment_id="b", text="Harm. Reports. So look at both sides.", kind="narration"
        ),
    ]
    out = trim_segments_to_max_chars(parts, 40)
    assert [s.text for s in out] == ["One point only.", "So look at both sides."]


def _write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *drafts: list[str]) -> tuple[Any, Any]:
    """The real writer for a 20-second English script (320 characters), with made-up replies."""
    asked: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content)["messages"][-1]["content"])
        texts = drafts[min(len(asked), len(drafts)) - 1]
        answer = {"segments": [{**part, "source_ids": []} for part in _parts(*texts)]}
        return httpx.Response(200, json={"message": {"content": json.dumps(answer)}})

    ctx = make_ctx(tmp_path, "run_writer", httpx.MockTransport(reply), monkeypatch)
    brief = {"topic": "ports", "language": "en", "target_duration_s": 20}
    result = OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_default",
            job_id="job",
            brief_ref=ctx.write_artifact(json.dumps(brief).encode()),
            research_ref=ctx.write_artifact(json.dumps({"sources": []}).encode()),
            params={"urdu_chars_per_second": 16.0, "spoken_char_cap": 320},
        )
    )
    return asked, [segment.text for segment in result["segments"]]


SENTENCE = "The harbour opens its gate before the sun is up."  # 48 characters
CLOSING = "So look at both sides."


def test_a_draft_that_is_much_too_long_goes_back_to_the_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    long = [" ".join([SENTENCE] * 6), f"{SENTENCE} {SENTENCE} {CLOSING}"]
    short = [" ".join([SENTENCE] * 5), f"{SENTENCE} {CLOSING}"]
    asked, texts = _write(tmp_path, monkeypatch, long, short)
    assert len(asked) == 2 and "closing sentence" in asked[1]
    assert "Do not exceed 320 characters" in asked[1]
    assert texts == short


def test_a_draft_a_little_over_the_asked_length_loses_a_sentence_without_a_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked, texts = _write(tmp_path, monkeypatch, [" ".join([SENTENCE] * 6), CLOSING])
    assert len(asked) == 1
    assert sum(map(len, texts)) <= 320 and texts[-1].endswith(CLOSING)


def test_the_real_editor_is_told_what_the_client_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content)["messages"][-1]["content"])
        answer = {"verdict": "reject", "reasons": [REASON], "scores": {}}
        return httpx.Response(200, json={"message": {"content": json.dumps(answer)}})

    ctx = make_ctx(tmp_path, "run_editor", httpx.MockTransport(reply), monkeypatch)
    script = ctx.write_artifact(json.dumps({"segments": _parts("Ports open early.")}).encode())
    result = OllamaCloudScriptReview(ctx).execute(
        ScriptReviewRequest(
            tenant_id="tenant_default",
            job_id="job",
            script_ref=script,
            topic="the impact of AI on society",
        )
    )
    assert result["approved"] is False
    assert "the impact of AI on society" in seen[0]


def test_the_script_part_runs_alone_and_stops_before_the_voice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A free rehearsal of the cheap proof: fixtures instead of paid models."""
    spoken: list[Any] = []
    voice = BUILTIN_ADAPTERS["fake_voice"]
    monkeypatch.setattr(voice, "execute", lambda *args: spoken.append(args))
    log = script_part.run("script_part_test", tmp_path / "out", "en", "offline_fake")
    assert log["result"] == "waiting_approval" and log["cents_booked"] == 0
    assert not spoken
    assert (tmp_path / "out" / "script.md").read_text(encoding="utf-8").strip()
    told = (tmp_path / "out" / "story.md").read_text(encoding="utf-8")
    assert "Fact check:" in told and "## Script" in told
