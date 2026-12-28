"""The planted-error set and its scoring. Free: the model replies are made here, not bought."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from tests.m1_helpers import make_ctx
from tests.script_eval import fact_check_eval as ev

from vp.failures import FailureType, PipelineFailure
from vp.ledger import shared
from vp.source_gate import numbers_in, unsourced_numbers

GROUPS = ev.load()
SENTENCES = [s for _, sentences in GROUPS for s in sentences]


def test_the_set_is_balanced() -> None:
    assert len(SENTENCES) == 120
    assert Counter(s.should_pass for s in SENTENCES) == {True: 60, False: 60}
    assert Counter(s.language for s in SENTENCES) == {"en": 60, "ur": 60}
    assert len({(s.group, s.text) for s in SENTENCES}) == 120
    kinds = Counter(s.kind for s in SENTENCES if not s.should_pass)
    assert set(kinds) == {
        "number",
        "name",
        "date",
        "not",
        "stronger",
        "promise",
        "wider",
        "cause",
        "added",
    }
    assert all(s.kind == "" for s in SENTENCES if s.should_pass)


def test_the_order_gives_nothing_away() -> None:
    for _, sentences in GROUPS:
        first_half = [s.should_pass for s in sentences[:5]]
        assert first_half != [True] * 5


def test_true_sentences_hold_no_number_their_page_lacks() -> None:
    """Otherwise code would refuse a true sentence and the set itself would be wrong."""
    for group, sentences in GROUPS:
        sources = [
            {"title": s["title"], "content": s["text"], "publication_date": s.get("date")}
            for s in group["sources"]
        ]
        for sentence in sentences:
            if sentence.should_pass:
                assert not unsourced_numbers(sentence.text, sources), sentence.text


Decide = Callable[[ev.Sentence], bool]


def _run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, says_supported: Decide
) -> dict[str, object]:
    """Send the whole set through the real evidence review with a pretend model."""
    make_ctx(tmp_path, "run_eval", httpx.MockTransport(lambda _r: httpx.Response(500)), monkeypatch)
    outcomes = []
    for group, sentences in GROUPS:
        by_text = {s.text.rstrip("۔.?!"): s for s in sentences}  # noqa: RUF001
        first = group["sources"][0]["text"]

        def handler(
            request: httpx.Request, by_text: dict[str, ev.Sentence] = by_text, quote: str = first
        ) -> httpx.Response:
            prompt = json.loads(request.content)["messages"][-1]["content"]
            source = re.findall(r"^- \[(src_\w+)\]", prompt, re.MULTILINE)[0]
            reply = []
            for claim_id, text in re.findall(r"^- \[(c\d+)\] (.*)$", prompt, re.MULTILINE):
                known = by_text.get(text.rstrip("۔.?!"))  # noqa: RUF001
                # A sentence that was split keeps the verdict of the whole sentence.
                known = known or next(s for key, s in by_text.items() if text in key)
                ok = says_supported(known)
                reply.append(
                    {
                        "claim_id": claim_id,
                        "status": "supported" if ok else "unsupported",
                        "source_ids": [source] if ok else [],
                        "quote": quote if ok else "",
                    }
                )
            return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

        outcomes += ev.check_group(
            group, sentences, run_id="run_eval", transport=httpx.MockTransport(handler)
        )
    return ev.score(outcomes)


def test_a_model_that_says_yes_to_everything_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _run(tmp_path, monkeypatch, lambda _s: True)
    assert result["passed"] is False
    # Code alone catches only wrong numbers in digits. This is why a model is needed.
    alone = result["model_alone"]
    assert isinstance(alone, dict)
    assert alone["caught_share"] == 0.0, "code must not hide what the model itself let through"
    assert alone["missed_but_code_caught"]
    missed = result["missed"]
    assert isinstance(missed, list)
    missed_kinds = {kind for kind, _, _ in missed}
    assert all(not numbers_in(text) for kind, _, text in missed if kind == "number")
    assert {"name", "promise", "not", "cause"} <= missed_kinds


def test_a_model_that_refuses_everything_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _run(tmp_path, monkeypatch, lambda _s: False)
    assert result["caught_share"] == 1.0
    assert result["passed"] is False


def _outcomes(missed: dict[str, int], refused_true: int) -> list[ev.Outcome]:
    left = dict(missed)
    out = []
    for s in SENTENCES:
        if s.should_pass:
            out.append(ev.Outcome(s, refused_true <= 0, ""))
            refused_true -= 1
        else:
            slip = left.get(s.kind, 0) > 0
            left[s.kind] = left.get(s.kind, 0) - 1
            out.append(ev.Outcome(s, slip, ""))
    return out


@pytest.mark.parametrize(
    ("missed", "refused_true", "passed"),
    [
        ({}, 0, True),
        ({"added": 3}, 6, True),
        ({"added": 4}, 0, False),
        ({"name": 1}, 0, False),
        ({"number": 1}, 0, False),
        ({}, 7, False),
    ],
)
def test_the_pass_line(missed: dict[str, int], refused_true: int, passed: bool) -> None:
    assert ev.score(_outcomes(missed, refused_true))["passed"] is passed


def test_the_default_command_sends_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*_a: object, **_k: object) -> None:
        raise AssertionError("no network call expected")

    monkeypatch.setattr(httpx.Client, "send", refuse)
    assert ev.main([]) == 0
    printed = capsys.readouterr().out
    assert "12 calls" in printed
    assert "Nothing was sent." in printed


def test_a_paid_run_needs_a_name_and_a_place_for_the_result() -> None:
    with pytest.raises(SystemExit):
        ev.main(["--paid"])


def _paid_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str | None, limit: int = 1000
) -> tuple[int, dict[str, object]]:
    """The paid command with a pretend checker that is always right. One group may break."""

    def check(
        group: dict[str, object], sentences: list[ev.Sentence], *, run_id: str
    ) -> list[ev.Outcome]:
        shared.reserve(
            entry_key=f"{run_id}:{group['id']}",
            job_id=run_id,
            provider_id="openai",
            amount_minor=3,
            daily_cap_minor=400,
        )
        if group["id"] == broken:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "unusable reply")
        return [ev.Outcome(s, s.should_pass, "", s.should_pass) for s in sentences]

    monkeypatch.setattr(ev, "check_group", check)
    out = tmp_path / "result.json"
    code = ev.main(["--paid", "--run-id", "r", "--out", str(out), "--limit-cents", str(limit)])
    return code, json.loads(out.read_text(encoding="utf-8"))


def test_a_perfect_complete_run_passes_and_counts_its_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, report = _paid_run(tmp_path, monkeypatch, broken=None)
    assert (code, report["passed"], report["cents"]) == (0, True, 36)


def test_an_unusable_reply_keeps_the_other_results_but_never_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = str(GROUPS[3][0]["id"])
    code, report = _paid_run(tmp_path, monkeypatch, broken=broken)
    assert code == 1
    assert report["passed"] is False
    assert report["groups_without_a_usable_reply"] == [broken]
    assert report["sentences"] == 110


def test_a_run_that_reaches_its_limit_stops_and_never_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, report = _paid_run(tmp_path, monkeypatch, broken=None, limit=25)
    assert code == 1
    assert report["passed"] is False
    assert report["cents"] == 6
