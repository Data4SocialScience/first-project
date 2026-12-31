"""The AI director only picks from the menu; anything unusable becomes today's automatic edit."""

# ruff: noqa: RUF001
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import httpx
import pytest

from test_every_style_passes_its_own_check import STYLES, _narration, _scenes
from test_r5_05_fail_closed import MockTransport, _make_ctx
from vp.adapters.builtins.edit_adapters import EditPlanner
from vp.contracts.capabilities import EditPlanningRequest
from vp.director import direct, quote_problem
from vp.failures import FailureType, PipelineFailure
from vp.profiles import load_style_profile
from vp.recipes import plan_passes
from vp.visual_story import fitted_beat_count, story_plan

PLACES = "سعودی عرب میں حملات، جن میں شائبہ آئل فیلڈ اور کنگ فہد انٹرنیشنل ایئرپورٹ شامل ہیں، نے پریشان کر دیا ہے۔"


@pytest.mark.parametrize(
    ("quote", "text", "language", "why"),
    [
        ("شائبہ آئل فیلڈ", PLACES, "ur", ""),
        ("Abu Dhabi", "Ships wait near Abu Dhabi and Dubai.", "en", ""),
        ("Iran attacked Dubai", "There is no proof that Iran attacked Dubai.", "en", "no"),
        ("Abu Dhabi", "Officials say Abu Dhabi was hit.", "en", "say"),
        ("Abu Dhabi", "Abu Dhabi was hit. That is false.", "en", "takes it back"),
        ("Prices fell 50%", "Prices fell 50% this year.", "en", "numbers"),
        ("تہران", "تہران نے حملہ نہیں کیا۔", "ur", "نہیں"),
        ("117 ڈالر", "قیمت 117 ڈالر سے بھی تجاوز کر گئی۔", "ur", "numbers"),
        ("حملہ کیا", "تہران نے حملہ کیا۔", "ur", "statement"),
        ("New Delhi", "Ships wait near Abu Dhabi.", "en", "not spoken"),
    ],
)
def test_a_quote_may_not_say_more_than_its_sentence(
    quote: str, text: str, language: str, why: str
) -> None:
    problem = quote_problem(quote, text, language)
    assert why in problem if why else problem == ""


def _job(
    path: Path = STYLES[-1], names_at: int = 60
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rng = random.Random(5)
    words = _narration(60.0, rng)
    for word, name in zip(words[names_at:], ("Abu", "Dhabi", "and", "Dubai", "wait"), strict=False):
        word["word"] = name
    pacing = load_style_profile(path).pacing.model_dump()
    beats = fitted_beat_count(60, pacing, 6)
    assert beats
    params = {"total_duration_s": 60.0, "pacing": pacing, "word_timings": words, "language": "en"}
    return _scenes(beats, words), params


def _answer(count: int, **special: Any) -> str:
    rows = [
        {"n": n, "pace": "normal", "treatment": "full", "list": None} for n in range(1, count + 1)
    ]
    for key, value in special.items():
        rows[int(key[1:]) - 1].update(value)
    return "```json\n" + json.dumps({"phrases": rows}) + "\n```"


def test_good_choices_reach_the_plan() -> None:
    scenes, params = _job()
    count = len({s["beat_id"] for s in scenes})
    named = 1 + next(i for i in range(count) if "Abu Dhabi and Dubai" in scenes[3 * i]["sentence"])
    special = {f"p{named}": {"pace": "calm", "list": ["Abu Dhabi", "Dubai"]}}
    special[f"p{count}"] = {"pace": "quick", "treatment": "windows_3"}
    special["p1"] = {"treatment": "windows_2"}  # never in the opening
    plan, record = direct(scenes, params, lambda *_: _answer(count, **special))
    assert record["used"] and plan_passes(plan, params)
    assert record["notes"] == ["phrase 1: there was no room for windows_2"]
    assert [r["recipe"] for r in plan if r["beat_id"] == f"b{count - 1}"] == ["windows_3"] * 3
    [(row, text)] = [(r, g) for r in plan for g in r.get("graphics") or []]
    spoken = [w["start_s"] for w in params["word_timings"][60:64]]
    assert row["timeline_start_s"] + text["at_s"] == pytest.approx(spoken[0], abs=0.01)
    assert text["item_times_s"] == [0.0, pytest.approx(spoken[3] - spoken[0], abs=0.01)]


@pytest.mark.parametrize(("opening_text", "shown"), [("Two cities, one road", 0), (None, 1)])
def test_an_early_list_gives_way_only_to_an_opening_text_that_is_there(
    opening_text: str | None, shown: int
) -> None:
    scenes, params = _job(names_at=5)
    count = len({s["beat_id"] for s in scenes})
    answer = _answer(count, p1={"list": ["Abu Dhabi", "Dubai"]})
    plan, record = direct(scenes, {**params, "opening_text": opening_text}, lambda *_: answer)
    assert sum(len(row.get("graphics") or []) for row in plan) == shown
    assert record["notes"] == (["phrase 1: no list, too close to another text"] * (1 - shown))


def _two_sentences_per_phrase(names: dict[int, tuple[str, ...]]) -> tuple[Any, Any, list[int]]:
    """Phrases of two sentences, each with pictures of its own; `names` by phrase, into the second.

    The first name is also said alone in the first sentence of its phrase.
    """
    _, params = _job()
    words = params["word_timings"]
    ends = [i + 1 for i, w in enumerate(words) if w["word"].endswith(".")]
    first = [0, *ends][:-1]
    for phrase, said in names.items():
        words[first[2 * phrase] + 1]["word"] = said[0]
        for offset, name in enumerate(said, 2):
            words[first[2 * phrase + 1] + offset]["word"] = name
    sentences = [" ".join(w["word"] for w in words[a:b]) for a, b in zip(first, ends, strict=True)]
    scenes = [
        {
            "scene_id": f"s{3 * beat + shot}",
            "beat_id": f"b{beat}",
            "section_id": f"part{beat // 4}",
            "shot_size": ("wide", "medium", "close")[shot],
            "sentence": sentences[2 * beat + (shot > 0)],
            "visual_source": "stock",
        }
        for beat in range(len(sentences) // 2)
        for shot in range(3)
    ]
    return scenes, params, [first[2 * phrase + 1] + 2 for phrase in names]


def test_the_model_reads_every_sentence_of_a_phrase_once() -> None:
    scenes, params, _ = _two_sentences_per_phrase({})
    asked: list[str] = []
    direct(scenes, params, lambda _s, question, _n: asked.append(question) or "")  # type: ignore[func-returns-value]
    sentences = {s["sentence"] for s in scenes}
    assert len(sentences) == 2 * len({s["beat_id"] for s in scenes})
    assert all(asked[0].count(sentence) == 1 for sentence in sentences)


def test_a_list_from_a_later_sentence_stands_where_its_names_follow_each_other() -> None:
    scenes, params, [at] = _two_sentences_per_phrase({2: ("Lahore", "Multan")})
    count = len({s["beat_id"] for s in scenes})
    answer = _answer(count, p3={"list": ["Lahore", "Multan"]})
    plan, record = direct(scenes, params, lambda *_: answer)
    assert record["notes"] == []
    [(row, text)] = [(r, g) for r in plan for g in r.get("graphics") or []]
    spoken = [w["start_s"] for w in params["word_timings"][at : at + 2]]
    assert row["timeline_start_s"] + text["at_s"] == pytest.approx(spoken[0], abs=0.01)
    assert text["item_times_s"] == [0.0, pytest.approx(spoken[1] - spoken[0], abs=0.01)]


def test_a_list_is_taken_back_also_by_the_first_sentence_of_the_next_phrase() -> None:
    scenes, params, _ = _two_sentences_per_phrase({2: ("Lahore", "Multan")})
    scenes[9]["sentence"] = "That was a rumour."
    count = len({s["beat_id"] for s in scenes})
    answer = _answer(count, p3={"list": ["Lahore", "Multan"]})
    _, record = direct(scenes, params, lambda *_: answer)
    assert "phrase 3: no list, the next sentence takes it back" in record["notes"]


@pytest.mark.parametrize("path", STYLES, ids=lambda p: p.stem)
def test_calm_everywhere_still_gives_a_plan_that_passes(path: Path) -> None:
    scenes, params = _job(path)
    count = len({s["beat_id"] for s in scenes})
    calm = {f"p{n}": {"pace": "calm"} for n in range(1, count + 1)}
    plan, _ = direct(scenes, params, lambda *_: _answer(count, **calm))
    assert plan_passes(plan, params)


@pytest.mark.parametrize("answer", ["", "I cannot do that.", '{"phrases": [{"n": 1', _answer(1)])
def test_an_unusable_answer_is_asked_once_more_then_the_automatic_edit_is_used(answer: str) -> None:
    scenes, params = _job()
    asked: list[int] = []
    plan, record = direct(scenes, params, lambda _s, _u, n: asked.append(n) or answer)  # type: ignore[func-returns-value]
    assert asked == [0, 1]
    assert plan == story_plan(scenes, params)
    assert record["used"] is False and "not usable" in record["reason"]


def test_an_unclear_payment_is_never_sent_again_and_a_spending_limit_stops() -> None:
    scenes, params = _job()
    asked: list[int] = []

    def failing(kind: FailureType) -> Any:
        def ask(_system: str, _user: str, attempt: int) -> str:
            asked.append(attempt)
            raise PipelineFailure(kind, "no answer")

        return ask

    plan, record = direct(scenes, params, failing(FailureType.UNKNOWN_OUTCOME))
    assert asked == [0] and record["used"] is False and plan == story_plan(scenes, params)
    with pytest.raises(PipelineFailure, match="no answer"):
        direct(scenes, params, failing(FailureType.BUDGET_BLOCKED))


def test_the_planner_asks_only_when_it_is_switched_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through the real client and spend record, against a fake service."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-for-a-fake-service")
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")  # the provider the script uses
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    scenes, params = _job()
    count = len({s["beat_id"] for s in scenes})
    message = {"choices": [{"message": {"content": _answer(count, p3={"pace": "calm"})}}]}
    usage = {"prompt_tokens": 900, "completion_tokens": 300}
    service = MockTransport(lambda _: httpx.Response(200, json={**message, "usage": usage}))
    ctx = _make_ctx(tmp_path, transport=service, with_approval=True)
    shots = ctx.write_artifact(
        json.dumps({"scenes": [{**s, "script_segment_ids": ["s"]} for s in scenes]}).encode(),
        media_type="application/json", adapter_id="t", adapter_version="1",
    )  # fmt: skip

    def plan(**extra: Any) -> dict[str, Any]:
        result = EditPlanner(ctx).execute(
            EditPlanningRequest(
                tenant_id="tenant_test", job_id="job_test", script_ref=shots, shots_ref=shots,
                style_profile_hash="h", params={**params, "visual_story": True, **extra},
            )
        )  # fmt: skip
        return json.loads(ctx.read_bytes(result["artifacts"][0]["artifact_id"]))

    assert "direction" not in plan() and service.calls == []
    directed = plan(director={"model": "gpt-4o"})
    assert len(service.calls) == 1
    assert directed["direction"]["used"] is True
    assert directed["direction"]["choices"][2]["pace"] == "calm"
