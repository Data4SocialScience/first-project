"""The country of a finding, the ending and the one example stay in the script.

The first test video (30 December 2026) told findings about one country as if they were true
everywhere, lost what should be done to the length cut, and had no example. All pages and
replies here are made up; they prove what the code does, not how well a model writes.
"""
# ruff: noqa: RUF001

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.m1_helpers import make_ctx

from vp.contracts.capabilities import EvidenceReviewRequest, ScriptSegment, ScriptWritingRequest
from vp.providers.ollama import (
    OllamaCloudEvidenceReview,
    OllamaCloudScript,
    trim_segments_to_max_chars,
)
from vp.script_keep import Wanted, wanted_from

PAGE = (
    "Solar pumps changed farming in Kenya, the study found. Farmers there spend less on diesel. "
    "In Kitui the widow Amina waters forty goats with one small panel. "
    "The authors ask the government for cheaper loans and repair courses."
)
OUTLINE: dict[str, Any] = {
    "hook": {"text": "What do solar pumps change for farmers?"},
    "key_points": [
        {"point": "Farmers spend less on diesel.", "source_ids": ["src_a"]},
        {"point": "Poor farmers cannot pay for a pump.", "source_ids": ["src_a"]},
        {"point": "Broken pumps stay broken.", "source_ids": ["src_a"]},
    ],
    "place": "Kenya",
    "example": {
        "text": "In Kitui the widow Amina waters forty goats with one small panel.",
        "source_ids": ["src_a"],
    },
    "takeaway": {"text": "Cheaper loans and repair courses are needed."},
}
WITHOUT = [
    "What do solar pumps change for farmers?",
    "Farmers with a pump spend less on diesel.",
    "But many poor farmers cannot pay for one.",
    "The study asks for cheaper loans and for repair courses. Sun alone is not enough.",
]
COMPLETE = [
    "What do solar pumps change for farmers in Kenya?",
    "Farmers with a pump spend less on diesel.",
    "In Kitui, Amina waters forty goats with one small panel.",
    "The study asks for cheaper loans and for repair courses. Sun alone is not enough.",
]


def _parts(*texts: str, first: str = "hook") -> list[ScriptSegment]:
    return [
        ScriptSegment(segment_id=f"s{n}", text=text, kind="narration" if n else first)
        for n, text in enumerate(texts)
    ]


def _texts(parts: list[ScriptSegment]) -> list[str]:
    return [part.text for part in parts]


def _length(texts: list[str]) -> int:
    return sum(map(len, texts))


# --- What goes first when a script is too long --------------------------------------------


def test_a_repeated_point_goes_before_what_should_be_done() -> None:
    texts = [
        "What do solar pumps change for farmers?",
        "Farmers with solar pumps spend less money on diesel.",
        "Many villages have no mechanic. With solar pumps farmers spend less on diesel.",
        "The government should offer cheaper loans. Schools could teach repairs. Sun is not enough.",
    ]
    out = _texts(trim_segments_to_max_chars(_parts(*texts), _length(texts) - 20))
    assert out == [texts[0], texts[1], "Many villages have no mechanic.", texts[3]]


def test_a_repeated_point_goes_first_in_urdu_too() -> None:
    texts = [
        "شمسی پمپ کسانوں کے لیے کیا بدلتے ہیں؟",
        "شمسی پمپ سے کسانوں کا ڈیزل پر خرچ گھٹتا ہے۔",
        "شمسی پمپ والے کسانوں کا ڈیزل کا خرچ کم ہے۔ کئی دیہات میں مرمت کرنے والا نہیں۔",
        "حکومت سستے قرضے دے۔ سکول مرمت سکھائیں۔ صرف دھوپ کافی نہیں۔",
    ]
    out = _texts(trim_segments_to_max_chars(_parts(*texts), _length(texts) - 20))
    assert out == [texts[0], texts[1], "کئی دیہات میں مرمت کرنے والا نہیں۔", texts[3]]


def test_the_example_and_the_only_sentence_with_the_country_outlast_other_points() -> None:
    texts = [
        "What do solar pumps change?",
        "Diesel costs less in Kenya. Neighbours borrow water.",
        "Prices fell again. In Kitui, Amina waters forty goats with one small panel.",
        "Cheaper loans would help. Sun is not enough.",
    ]
    out = _texts(
        trim_segments_to_max_chars(_parts(*texts), _length(texts) - 40, wanted_from(OUTLINE))
    )
    assert out[1] == "Diesel costs less in Kenya."
    assert out[2] == "In Kitui, Amina waters forty goats with one small panel."
    assert out[3] == texts[3]


def test_the_ending_gives_only_when_nothing_else_is_left() -> None:
    texts = ["Why?", "One point only.", "Loans should be cheaper. Schools could help. That is it."]
    out = _texts(trim_segments_to_max_chars(_parts(*texts), _length(texts) - 10))
    assert out == ["Why?", "One point only.", "Loans should be cheaper. That is it."]


# --- What the plan wants, found again in the script -----------------------------------------


def test_a_script_that_says_all_of_it_lacks_nothing() -> None:
    assert wanted_from(OUTLINE).left_out(" ".join(COMPLETE)) == []


def test_what_is_missing_is_named_for_the_writer() -> None:
    place, example = wanted_from(OUTLINE).left_out(" ".join(WITHOUT))
    assert "Kenya" in place and "true everywhere" in place
    assert "Amina" in example


def test_words_of_the_topic_do_not_count_as_the_example() -> None:
    only_topic = "Poor farmers spend less on diesel when pumps are not broken."
    assert len(wanted_from(OUTLINE).left_out(f"Kenya. {only_topic}")) == 1


def test_an_urdu_country_counts_with_another_ending() -> None:
    wanted = wanted_from({"place": "پاکستان"})
    assert wanted.left_out("پاکستانی کسان کم ڈیزل خریدتے ہیں۔") == []
    assert len(wanted.left_out("کسان کم ڈیزل خریدتے ہیں۔")) == 1


@pytest.mark.parametrize(
    "plan", [None, {}, {"place": "", "example": None}, {"place": None, "example": []}, {"hook": 3}]
)
def test_a_plan_without_place_and_example_asks_for_nothing(plan: Any) -> None:
    assert wanted_from(plan) == Wanted()
    assert wanted_from(plan).left_out("Anything.") == []


# --- The real writer, with made-up replies ----------------------------------------------------


def _write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *drafts: list[str] | str,
    outline: dict[str, Any] = OUTLINE,
    region: str = "Kenya",
    page: str = PAGE,
    params: dict[str, Any] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """What the writer was asked after the plan, and the script it saved."""
    asked: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        messages = json.loads(request.content)["messages"]
        if "outline" in messages[0]["content"][:120]:
            content = json.dumps(outline)
        else:
            asked.append(messages[-1]["content"])
            draft = drafts[min(len(asked), len(drafts)) - 1]
            rows = [
                {"segment_id": f"s{n}", "text": text, "source_ids": ["src_a"]}
                for n, text in enumerate(draft)
            ]
            content = draft if isinstance(draft, str) else json.dumps({"segments": rows})
        return httpx.Response(200, json={"message": {"content": content}})

    ctx = make_ctx(tmp_path, "run_keep", httpx.MockTransport(reply), monkeypatch)
    brief = {
        "topic": "solar pumps",
        "language": "en",
        "target_duration_s": 14,
        "script_style": "explainer",
        "audience_region": region,
    }
    source = {"identifier": "src_a", "url": "https://a.example/a", "title": "Pumps"}
    result = OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_default",
            job_id="job",
            brief_ref=ctx.write_artifact(json.dumps(brief).encode()),
            research_ref=ctx.write_artifact(
                json.dumps({"sources": [{**source, "content": page}]}).encode()
            ),
            params={
                "urdu_chars_per_second": 16.0,
                "spoken_char_cap": 250,
                "spoken_duration_tolerance_pct": 0.25,
                **(params or {}),
            },
        )
    )
    return asked, json.loads(ctx.read_bytes(result["artifacts"][0].artifact_id))


def _spoken(script: dict[str, Any]) -> list[str]:
    return [part["text"] for part in script["segments"]]


def test_the_writer_puts_in_what_was_left_out_with_one_more_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked, script = _write(tmp_path, monkeypatch, WITHOUT, COMPLETE)
    assert len(asked) == 2
    assert "Name Kenya" in asked[1] and "Amina" in asked[1]
    assert _spoken(script) == COMPLETE
    assert script["left_out"] == []


def test_a_complete_draft_costs_no_extra_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked, script = _write(tmp_path, monkeypatch, COMPLETE)
    assert len(asked) == 1
    assert _spoken(script) == COMPLETE


@pytest.mark.parametrize("second", ["not json at all", WITHOUT, COMPLETE[:2]])
def test_a_second_draft_that_is_no_better_changes_nothing_and_stops_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second: Any
) -> None:
    asked, script = _write(tmp_path, monkeypatch, WITHOUT, second)
    assert len(asked) == 2
    assert _spoken(script) == WITHOUT
    assert len(script["left_out"]) == 2


def test_a_second_draft_cannot_bring_in_a_number_from_nowhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    invented = [*COMPLETE[:3], f"They save 83 dollars. {COMPLETE[3]}"]
    _asked, script = _write(tmp_path, monkeypatch, WITHOUT, invented)
    assert "83" not in " ".join(_spoken(script))


def test_a_repair_of_refused_sentences_is_not_sent_back_for_the_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked, _script = _write(
        tmp_path,
        monkeypatch,
        WITHOUT,
        params={"repair_instruction": "Remove one sentence.", "outline": OUTLINE},
    )
    assert len(asked) == 1


def test_the_writer_is_told_to_name_a_country_that_the_pages_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked, _script = _write(tmp_path, monkeypatch, COMPLETE)
    assert "The saved excerpts name Kenya" in asked[0]
    assert "Do not name that region" not in asked[0]


def test_a_country_that_no_page_names_is_still_kept_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked, script = _write(
        tmp_path,
        monkeypatch,
        [*COMPLETE[:3], f"Norway watches. {COMPLETE[3]}"],
        region="Norway",
    )
    assert "Do not name that region" in asked[0]
    assert "Norway" not in " ".join(_spoken(script))


# --- The fact check ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("attempt", "source_id", "asked_for_place"),
    [(0, "src_a", True), (1, "src_a", False), (0, "src_offer_1", False)],
)
def test_the_fact_check_asks_for_the_country_while_the_writer_can_still_add_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    attempt: int,
    source_id: str,
    asked_for_place: bool,
) -> None:
    rules: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        rules.append(json.loads(request.content)["messages"][0]["content"])
        verdict = {"claim_id": "c1", "status": "unsupported", "source_ids": [], "note": "Kenya"}
        return httpx.Response(200, json={"message": {"content": json.dumps([verdict])}})

    ctx = make_ctx(tmp_path, "run_check", httpx.MockTransport(reply), monkeypatch)
    source = {"identifier": source_id, "url": "", "title": "Pumps", "content": PAGE}
    segment = {"segment_id": "s1", "text": "Farmers spend less on diesel."}
    OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_default",
            job_id="job",
            claims_ref=ctx.write_artifact(
                json.dumps({"segments": [{**segment, "source_ids": [source_id]}]}).encode()
            ),
            sources_ref=ctx.write_artifact(json.dumps({"sources": [source]}).encode()),
            repair_attempt=attempt,
        )
    )
    assert ("true everywhere" in rules[0]) is asked_for_place
    assert "a wider group" in rules[0]
