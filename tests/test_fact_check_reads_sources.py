"""A sentence passes because a saved source says it, not because it carries a source number.

The model replies here are recorded by hand. They prove what the code does with a
verdict. They do not measure how good the model's own judgement is.
"""

from __future__ import annotations

import contextlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.m1_helpers import make_ctx

from vp.contracts.capabilities import EvidenceReviewRequest, ResearchRequest, ScriptWritingRequest
from vp.failures import FailureType, PipelineFailure
from vp.ledger import shared
from vp.providers.ollama import (
    OllamaCloudEvidenceReview,
    OllamaCloudResearch,
    OllamaCloudScript,
    classify_offer_fact_claim,
    extract_atomic_claims,
)
from vp.source_gate import extract_source_claims, numbers_in, review_script_claims

HOMEWORK_PAGE = (
    "A regular time and a quiet place are often suggested by teachers. "
    "Children who did 20 minutes of homework a day kept the habit for longer. "
    "The study did not measure anxiety."
)
OTHER_PAGE = "Parents in the survey said that praise worked better than sweets. " * 3
WEB_SOURCES = [
    {
        "identifier": "src_a",
        "url": "https://alpha.example/a",
        "title": "Homework habits",
        "publication_date": "2026-12-01",
        "status": "verified",
        "content": HOMEWORK_PAGE,
    },
    {
        "identifier": "src_b",
        "url": "https://beta.example/b",
        "title": "Praise and sweets",
        "publication_date": "2026-12-02",
        "status": "verified",
        "content": OTHER_PAGE,
    },
]
OFFER_SOURCES = [
    {
        "identifier": "src_offer_1",
        "url": "brief:offer_1",
        "title": "Offer 1",
        "content": "The app plans homework time for families.",
    },
    {
        "identifier": "src_offer_2",
        "url": "brief:offer_2",
        "title": "Offer 2",
        "content": "The first month is free.",
    },
]
TRUE_QUOTE = "A regular time and a quiet place are often suggested by teachers."

Verdict = Callable[[str, str], dict[str, Any]]


def _claims_in(prompt: str) -> list[tuple[str, str]]:
    return re.findall(r"^- \[(c\w+)\] (.*)$", prompt, re.MULTILINE)


def _supported(quote: str, source_id: str = "src_a") -> dict[str, Any]:
    return {"status": "supported", "source_ids": [source_id], "quote": quote}


def _review(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    segments: list[dict[str, Any]],
    verdict: Verdict,
    *,
    sources: list[dict[str, Any]] | None = None,
    claim_ids: bool = True,
    allow_search: bool = True,
    call_to_action: str = "",
) -> tuple[dict[str, str], list[str]]:
    """Run the evidence review. Returns status by spoken sentence, and the sentences sent."""
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        prompt = json.loads(request.content)["messages"][-1]["content"]
        reply = []
        for claim_id, text in _claims_in(prompt):
            sent.append(text)
            reply.append({"claim_id": claim_id, "statement": text, **verdict(claim_id, text)})
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    used = WEB_SOURCES if sources is None else sources
    ctx = make_ctx(tmp_path, "run_fact", httpx.MockTransport(handler), monkeypatch)
    script: dict[str, Any] = {"segments": segments, "call_to_action": call_to_action}
    if claim_ids:
        script["source_claims"] = extract_source_claims(used)
    res = OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
            sources_ref=ctx.write_artifact(json.dumps({"sources": used}).encode("utf-8")),
            allow_repair=False,
            allow_search=allow_search,
        )
    )
    return {str(c.sentence): str(c.status.value) for c in res["claim_map"]}, sent


def _segment(text: str, **extra: Any) -> dict[str, Any]:
    return {"segment_id": "s1", "text": text, "claim_id": "claim_1", **extra}


def _never(_claim_id: str, text: str) -> dict[str, Any]:
    raise AssertionError(f"no model call expected for {text!r}")


# --- News and explainer -----------------------------------------------------------------


def test_a_claim_id_alone_never_supports_a_sentence() -> None:
    script = {
        "source_claims": extract_source_claims(WEB_SOURCES),
        "segments": [_segment("Harvard proved that homework cures anxiety.")],
    }
    rows = review_script_claims(script, WEB_SOURCES)
    assert rows is not None
    assert [row["status"] for row in rows] == ["unchecked"]


def test_false_sentence_with_a_source_number_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    false = "Harvard proved that homework cures anxiety."
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        [_segment(false)],
        lambda _i, _t: {"status": "unsupported", "source_ids": [], "quote": ""},
    )
    assert sent == [false]
    assert statuses == {false: "unsupported"}


def test_true_sentences_still_pass_in_english_and_urdu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    english = "Teachers often suggest a fixed time and a quiet spot."
    urdu = "روزانہ ۲۰ منٹ ہوم ورک کرنے والے بچوں کی عادت زیادہ دیر قائم رہی۔"  # noqa: RUF001
    quotes = {
        english: TRUE_QUOTE,
        urdu: "Children who did 20 minutes of homework a day kept the habit for longer.",
    }
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [_segment(english), {**_segment(urdu), "segment_id": "s2"}],
        lambda _i, text: _supported(quotes[text]),
    )
    assert statuses == {english: "supported", urdu: "supported"}


@pytest.mark.parametrize(
    ("sentence", "reply"),
    [
        pytest.param(
            "Harvard proved that homework cures anxiety.",
            _supported("Harvard proved that homework cures anxiety."),
            id="quote is not on the page",
        ),
        pytest.param(
            "Harvard proved that homework cures anxiety.",
            _supported(""),
            id="no quote",
        ),
        pytest.param(
            "Harvard proved that homework cures anxiety.",
            _supported("homework"),
            id="one word is not a quote",
        ),
        pytest.param(
            "Teachers suggest a quiet place.",
            _supported(TRUE_QUOTE, "src_b"),
            id="quote is on another page than the cited one",
        ),
        pytest.param(
            "Children need 45 minutes of homework a day.",
            _supported("Children who did 20 minutes of homework a day kept the habit for longer."),
            id="number is not in the source",
        ),
        pytest.param(
            "بچوں کو روزانہ ۴۵ منٹ ہوم ورک کرنا چاہیے۔",  # noqa: RUF001
            _supported("Children who did 20 minutes of homework a day kept the habit for longer."),
            id="Urdu number is not in the source",
        ),
        pytest.param(
            "Homework raises grades by 40 percent.",
            {"status": "opinion", "source_ids": [], "quote": ""},
            id="unsourced number called an opinion",
        ),
        pytest.param(
            "Harvard proved that homework cures anxiety.",
            {"status": "not_applicable", "source_ids": [], "quote": ""},
            id="a status that is not a verdict",
        ),
    ],
)
def test_code_overrules_a_model_that_is_too_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sentence: str, reply: dict[str, Any]
) -> None:
    statuses, _ = _review(tmp_path, monkeypatch, [_segment(sentence)], lambda _i, _t: reply)
    assert statuses == {sentence: "unsupported"}


def test_a_sentence_the_writer_left_out_of_its_list_is_still_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    true = "Teachers suggest a quiet place."
    hidden = "Harvard proved that homework cures anxiety."
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        [_segment(f"{true} {hidden}", sentences=[{"sentence": true, "claim_id": "claim_1"}])],
        lambda _i, text: (
            _supported(TRUE_QUOTE)
            if text == true
            else {"status": "unsupported", "source_ids": [], "quote": ""}
        ),
    )
    assert hidden in sent
    assert statuses == {true: "supported", hidden: "unsupported"}


def test_a_sentence_already_cut_from_the_spoken_text_does_not_stop_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    true = "Teachers suggest a quiet place."
    cut = "Harvard proved that homework cures anxiety."
    listed = [{"sentence": s, "claim_id": "claim_1"} for s in (true, cut)]
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [_segment(true, sentences=listed)],
        lambda _i, _t: _supported(TRUE_QUOTE),
    )
    assert statuses == {true: "supported"}


def test_a_question_that_carries_a_fact_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cited = "Did you know Harvard proved that homework cures anxiety?"
    plain = "What works at your home?"
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        [_segment(cited), {"segment_id": "s2", "text": plain, "claim_id": ""}],
        lambda _i, text: {
            "status": "unsupported" if text == cited else "opinion",
            "source_ids": [],
            "quote": "",
        },
    )
    assert sent == [cited, plain]
    assert statuses == {cited: "unsupported", plain: "opinion"}


def test_a_short_sentence_is_not_hidden_by_a_longer_one_that_says_the_opposite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = "Doctors deny it works."
    _, sent = _review(
        tmp_path,
        monkeypatch,
        [_segment(f"{listed} It works.", sentences=[{"sentence": listed, "claim_id": "claim_1"}])],
        lambda _i, _t: {"status": "unsupported", "source_ids": [], "quote": ""},
    )
    assert sent == [listed, "It works."]


def test_a_claim_with_a_question_behind_it_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "Harvard proved that homework cures anxiety. Surprised?"
    true = "Teachers suggest a quiet place."
    segments = [
        _segment(true),
        {"segment_id": "s2", "text": text, "sentences": [{"sentence": text, "claim_id": ""}]},
    ]
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        segments,
        lambda _i, said: (
            _supported(TRUE_QUOTE)
            if said == true
            else {"status": "unsupported", "source_ids": [], "quote": ""}
        ),
    )
    assert text in sent
    assert statuses[text] == "unsupported"


def test_a_known_bad_claim_id_is_refused_without_a_paid_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "Teachers suggest a quiet place."
    statuses, sent = _review(tmp_path, monkeypatch, [_segment(text, claim_id="claim_99")], _never)
    assert sent == []
    assert statuses == {text: "unsupported"}


@pytest.mark.parametrize("claim_ids", [True, False])
def test_the_writers_opinion_mark_does_not_skip_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, claim_ids: bool
) -> None:
    false = "Harvard proved that homework cures anxiety."
    segment = _segment(false, is_opinion=True)
    if not claim_ids:
        segment["claim_id"] = ""
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        [segment],
        lambda _i, _t: {"status": "unsupported", "source_ids": [], "quote": ""},
        claim_ids=claim_ids,
    )
    assert len(sent) == 1
    assert statuses == {false: "unsupported"}


def _reply_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: list[Any]
) -> tuple[list[str], Callable[[], Any]]:
    """Review two true sentences while the model gives these replies, the last one repeatedly."""
    prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        prompts.append(json.loads(request.content)["messages"][-1]["content"])
        reply = replies[min(len(prompts), len(replies)) - 1]
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(200, json={"message": {"content": content}})

    ctx = make_ctx(tmp_path, "run_fact", httpx.MockTransport(handler), monkeypatch)
    script = {
        "source_claims": extract_source_claims(WEB_SOURCES),
        "segments": [_segment("Teachers suggest a quiet place. A fixed time helps too.")],
    }
    request = EvidenceReviewRequest(
        tenant_id="tenant_default",
        job_id="job_fact",
        claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
        sources_ref=ctx.write_artifact(json.dumps({"sources": WEB_SOURCES}).encode("utf-8")),
    )
    return prompts, lambda: OllamaCloudEvidenceReview(ctx).execute(request)


GOOD = [{"claim_id": claim_id, **_supported(TRUE_QUOTE)} for claim_id in ("c1", "c2")]


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param("All sentences are fine.", id="prose"),
        pytest.param("", id="empty"),
        pytest.param(json.dumps(GOOD)[:-20], id="cut off"),
        pytest.param([], id="no sentences"),
        pytest.param(GOOD[:1], id="one sentence left out"),
        pytest.param([GOOD[0], GOOD[0]], id="one sentence twice, one left out"),
        pytest.param([*GOOD, GOOD[1]], id="one sentence twice"),
        pytest.param([GOOD[0], {**GOOD[1], "claim_id": "c9"}], id="unknown sentence"),
        pytest.param(["c1", "c2"], id="ids without a verdict"),
        pytest.param({"c1": "supported", "c2": "supported"}, id="not a list"),
    ],
)
def test_a_missing_incomplete_or_unreadable_reply_accepts_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reply: Any
) -> None:
    prompts, review = _reply_with(tmp_path, monkeypatch, [reply])
    with pytest.raises(PipelineFailure) as stopped:
        review()
    assert stopped.value.failure_type == FailureType.INTEGRITY_FAILED
    assert len(prompts) == 2, "one question and one retry, never more"


def test_one_check_never_makes_more_than_two_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unreadable first, incomplete second: there is no third paid call."""
    prompts, review = _reply_with(tmp_path, monkeypatch, ["no JSON", GOOD[:1], GOOD])
    with pytest.raises(PipelineFailure):
        review()
    assert len(prompts) == 2


@pytest.mark.parametrize("first", ["no JSON", GOOD[:1]])
def test_the_retry_asks_for_everything_the_check_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: Any
) -> None:
    prompts, review = _reply_with(tmp_path, monkeypatch, [first, GOOD])
    assert [str(c.status) for c in review()["claim_map"]] == ["supported", "supported"]
    added = prompts[1].removeprefix(prompts[0])
    for needed in ("c1", "c2", "claim_id", "status", "source_ids", "quote"):
        assert needed in added


@pytest.mark.parametrize("verdict", [None, "", "SUPPORTED?", "true"])
def test_a_sentence_without_a_real_verdict_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verdict: Any
) -> None:
    _, review = _reply_with(tmp_path, monkeypatch, [[GOOD[0], {**GOOD[1], "status": verdict}]])
    assert [str(c.status) for c in review()["claim_map"]] == ["supported", "unsupported"]


@pytest.mark.parametrize("source_ids", [None, "src_a", 7, {"src_a": 1}])
def test_a_source_list_in_the_wrong_shape_proves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source_ids: Any
) -> None:
    broken = {**GOOD[1], "source_ids": source_ids}
    _, review = _reply_with(tmp_path, monkeypatch, [[GOOD[0], broken]])
    assert [str(c.status) for c in review()["claim_map"]] == ["supported", "unsupported"]


def test_the_search_after_refusals_has_a_fixed_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pipeline asks two questions per refused sentence. Ten refusals must not mean 20 searches."""
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/web_search"):
            asked.append(json.loads(request.content)["query"])
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"message": {"content": "[]"}})

    ctx = make_ctx(tmp_path, "run_fact", httpx.MockTransport(handler), monkeypatch)
    queries = [q for n in range(10) for q in (f"claim {n}", f"claim {n} refuted")]
    request = ResearchRequest(
        tenant_id="tenant_default",
        job_id="job_fact",
        topic="Homework",
        queries=tuple(queries),
        is_supplemental=True,
    )
    with contextlib.suppress(PipelineFailure):
        OllamaCloudResearch(ctx).execute(request)
    assert asked == queries[:8]


def _paid_ctx(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx.Request], httpx.Response],
) -> Any:
    ctx = make_ctx(tmp_path, "run_paid", httpx.MockTransport(handler), monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "fake_openai_key")
    monkeypatch.delenv("VP_M1_MODEL", raising=False)
    return ctx


def test_every_paid_call_is_in_the_spend_record_before_it_is_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check, its one retry, and the search after a refusal."""
    booked_when_sent: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        booked_when_sent.append(shared.status(400, 300)["total_minor"])
        usage = {"prompt_tokens": 20_000, "completion_tokens": 1_000}
        if request.url.path.endswith("/responses"):
            return httpx.Response(200, json={"output": [], "usage": usage})
        content = "no JSON" if len(booked_when_sent) == 1 else json.dumps(GOOD)
        body = {"choices": [{"message": {"content": content}}], "usage": usage}
        return httpx.Response(200, json=body)

    ctx = _paid_ctx(tmp_path, monkeypatch, handler)
    script = {
        "source_claims": extract_source_claims(WEB_SOURCES),
        "segments": [_segment("Teachers suggest a quiet place. A fixed time helps too.")],
    }
    OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
            sources_ref=ctx.write_artifact(json.dumps({"sources": WEB_SOURCES}).encode("utf-8")),
        )
    )
    OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            topic="Homework",
            queries=("claim", "claim refuted"),
            is_supplemental=True,
        )
    )
    assert len(booked_when_sent) == 3
    assert 0 < booked_when_sent[0] < booked_when_sent[1] < booked_when_sent[2]


def test_the_kill_switch_stops_the_check_before_anything_is_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("no paid call may leave when spending is stopped")

    ctx = _paid_ctx(tmp_path, monkeypatch, handler)
    shared.set_kill_switch(True, reason="test", by="test")
    script = {
        "source_claims": extract_source_claims(WEB_SOURCES),
        "segments": [_segment("Teachers suggest a quiet place.")],
    }
    with pytest.raises(PipelineFailure, match="kill switch"):
        OllamaCloudEvidenceReview(ctx).execute(
            EvidenceReviewRequest(
                tenant_id="tenant_default",
                job_id="job_fact",
                claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
                sources_ref=ctx.write_artifact(
                    json.dumps({"sources": WEB_SOURCES}).encode("utf-8")
                ),
            )
        )


# --- Marketing --------------------------------------------------------------------------


@pytest.mark.parametrize("source_ids", [["src_offer_1"], []])
def test_an_invented_promise_in_marketing_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source_ids: list[str]
) -> None:
    false = "Our app is approved by doctors."
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        [{"segment_id": "s1", "text": false, "source_ids": source_ids}],
        lambda _i, _t: {"status": "unsupported", "source_ids": [], "quote": ""},
        sources=OFFER_SOURCES,
        claim_ids=False,
        allow_search=False,
    )
    assert len(sent) == 1
    assert statuses == {false: "unsupported"}


def test_true_marketing_sentences_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fact = "You pay nothing in the first month."
    invitation = "Try it with your family tonight."
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [
            {"segment_id": "s1", "text": fact, "source_ids": ["src_offer_2"]},
            {"segment_id": "s2", "text": invitation, "source_ids": [], "kind": "cta"},
        ],
        lambda _i, text: (
            _supported("The first month is free.", "src_offer_2")
            if text.startswith("You pay")
            else {"status": "opinion", "source_ids": [], "quote": ""}
        ),
        sources=OFFER_SOURCES,
        claim_ids=False,
        allow_search=False,
    )
    assert statuses == {fact: "supported", invitation: "opinion"}


def test_an_invented_marketing_number_is_refused_even_as_opinion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    false = "Families save 5 hours every week."
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [{"segment_id": "s1", "text": false, "source_ids": []}],
        lambda _i, _t: {"status": "opinion", "source_ids": [], "quote": ""},
        sources=OFFER_SOURCES,
        claim_ids=False,
        allow_search=False,
    )
    assert statuses == {false: "unsupported"}


def test_the_phone_number_in_the_call_to_action_is_left_to_the_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "Call 0300 1234567 today."
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        [{"segment_id": "s1", "text": text, "source_ids": [], "kind": "cta"}],
        lambda _i, _t: {"status": "opinion", "source_ids": [], "quote": ""},
        sources=OFFER_SOURCES,
        claim_ids=False,
        allow_search=False,
    )
    assert len(sent) == 1
    assert statuses == {text: "opinion"}


def _closing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    text: str,
    *,
    kind: str = "cta",
    source_ids: tuple[str, ...] = (),
    call_to_action: str = "",
    reply: dict[str, Any] | None = None,
) -> str:
    """The writer marks the line as opinion and the model agrees, unless a reply is given."""
    line = {"text": text, "source_ids": list(source_ids), "is_opinion": True}
    said = reply or {"status": "opinion", "source_ids": [], "quote": ""}
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [{"segment_id": "s9", "kind": kind, **line, "sentences": [line]}],
        lambda _i, _t: said,
        sources=OFFER_SOURCES,
        claim_ids=False,
        allow_search=False,
        call_to_action=call_to_action,
    )
    return "unsupported" if "unsupported" in statuses.values() else "accepted"


INVENTED_OFFERS = [
    "Get 50% off today.",
    "Call now and save 9000 rupees.",
    "Order today, 100% cure guaranteed.",
    "Order today, results guaranteed.",
    "Order today and get half price.",
    "Buy now, your money back if it fails.",
    "Order now, approved by doctors.",
    "Call 0300 1234567 and save 9000 rupees.",
    "Call 0800 78601 500 rupees off today.",
    "Visit fake-shop.com today.",
    "Visit www.fake-shop.com/sale today.",
    "Visit fake-shop dot com today.",
    "Write to help@fake-shop.com today.",
    "آج ہی ۵۰ فیصد رعایت حاصل کریں۔",  # noqa: RUF001
    "آج ہی آرڈر کریں، نتیجے کی گارنٹی ہے۔",  # noqa: RUF001
    "ابھی فون کریں اور ۹۰۰۰ روپے بچائیں۔",  # noqa: RUF001
]


@pytest.mark.parametrize("text", INVENTED_OFFERS)
@pytest.mark.parametrize("kind", ["cta", "narration"])
@pytest.mark.parametrize("source_ids", [(), ("src_offer_2",)])
def test_an_invented_offer_is_refused_in_the_closing_line_too(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    text: str,
    kind: str,
    source_ids: tuple[str, ...],
) -> None:
    got = _closing(tmp_path, monkeypatch, text, kind=kind, source_ids=source_ids)
    assert got == "unsupported"


@pytest.mark.parametrize("text", ["Our app is approved by doctors.", "Success is guaranteed."])
def test_a_real_quote_about_something_else_does_not_carry_a_promise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    reply = _supported("The first month is free.", "src_offer_2")
    assert _closing(tmp_path, monkeypatch, text, kind="narration", reply=reply) == "unsupported"


@pytest.mark.parametrize(
    "text",
    [
        "Start planning today.",
        "Feel free to call us.",
        "Try the first month free.",
        "پہلا مہینہ مفت آزمائیں۔",  # noqa: RUF001
        "Call 0300 1234567 today.",
        "Call +92 300 1234567 today.",
        "Call 111-222-333 today.",
        "آج ہی ۰۳۰۰ ۱۲۳۴۵۶۷ پر فون کریں۔",  # noqa: RUF001
    ],
)
def test_an_honest_closing_line_still_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    assert _closing(tmp_path, monkeypatch, text) == "accepted"


@pytest.mark.parametrize("source_ids", [(), ("src_offer_2",)])
def test_the_clients_own_call_to_action_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source_ids: tuple[str, ...]
) -> None:
    own = "Get 20% off at https://www.example.com/noor this week, money-back guarantee"
    for text, expected in (
        ("Get 20% off this week at example.com/noor.", "accepted"),
        ("Your money back, guaranteed.", "accepted"),
        ("Visit example.com today.", "accepted"),
        ("Get 30% off this week.", "unsupported"),
        ("Visit example.com/other today.", "unsupported"),
    ):
        got = _closing(tmp_path, monkeypatch, text, source_ids=source_ids, call_to_action=own)
        assert (text, got) == (text, expected)


def test_the_script_stage_hands_the_clients_call_to_action_to_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From the brief through the real script stage to the real check."""
    closing = "Order at example.com/noor today."
    body = " ".join(["The app plans homework time for families."] * 12)
    written = [
        {"segment_id": "a", "text": body, "kind": "narration", "source_ids": ["src_offer_1"]},
        {"segment_id": "b", "text": closing, "kind": "cta", "source_ids": [], "is_opinion": True},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        prompt = json.loads(request.content)["messages"][-1]["content"]
        reply: Any = {"segments": written}
        if "Factual Claims:" in prompt:
            assert "The client asked for this call to action" in prompt
            fact = "The app plans homework time for families."
            reply = [
                {"claim_id": claim_id, "status": "opinion", "source_ids": [], "quote": ""}
                if text.startswith("Order")
                else {"claim_id": claim_id, **_supported(fact, "src_offer_1")}
                for claim_id, text in _claims_in(prompt)
            ]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = make_ctx(tmp_path, "run_fact", httpx.MockTransport(handler), monkeypatch)
    brief = {
        "topic": "Homework app",
        "language": "en",
        "target_duration_s": 45.0,
        "script_style": "marketing",
        "cta": "Order at example.com/noor",
    }
    research = ctx.write_artifact(json.dumps({"sources": OFFER_SOURCES}).encode("utf-8"))
    script = OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            brief_ref=ctx.write_artifact(json.dumps(brief).encode("utf-8")),
            research_ref=research,
            params={
                "script_style": "marketing",
                "repair_instruction": "Edit the script.",
                # Its own speed, so a new value in targets.yaml does not change this test.
                "urdu_chars_per_second": 12.0,
            },
        )
    )
    checked = OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            claims_ref=script["artifacts"][0],
            sources_ref=research,
            allow_search=False,
        )
    )
    verdicts = [str(c.status) for c in checked["claim_map"] if "example.com" in c.statement]
    assert verdicts == ["opinion"]


def test_an_invented_address_is_refused_in_a_news_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "Read more at fake-news.com today."
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [_segment(text)],
        lambda _i, _t: {"status": "opinion", "source_ids": [], "quote": ""},
    )
    assert statuses == {text: "unsupported"}


def test_an_uncited_question_goes_to_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden = "Did you know that homework cures anxiety?"
    plain = "How do you start?"
    segments = [
        _segment("Teachers suggest a quiet place."),
        {"segment_id": "s2", "text": hidden, "claim_id": ""},
        {"segment_id": "s3", "text": plain, "claim_id": ""},
    ]
    replies = {
        hidden: {"status": "unsupported", "source_ids": [], "quote": ""},
        plain: {"status": "opinion", "source_ids": [], "quote": ""},
    }
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        segments,
        lambda _i, text: replies.get(text, _supported(TRUE_QUOTE)),
    )
    assert {hidden, plain} <= set(sent)
    assert statuses[hidden] == "unsupported"
    assert statuses[plain] == "opinion"


def test_urdu_digits_match_the_same_number_in_the_offer() -> None:
    facts = {"src_offer_1": {"content": "Cleaning costs 1,500 rupees, with 10% off in January."}}
    for text, expected in (
        ("صفائی صرف ۱۵۰۰ روپے میں، جنوری میں ۱۰ فیصد کم۔", "supported"),  # noqa: RUF001
        ("صفائی صرف ۱۲۰۰ روپے میں۔", "unsupported"),  # noqa: RUF001
    ):
        claim = {"statement": text, "source_ids": ["src_offer_1"]}
        assert classify_offer_fact_claim(claim, facts) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1,200,000 people", {"1200000"}),
        ("12,00,000 rupees", {"1200000"}),
        ("۱٬۵۰۰ روپے", {"1500"}),  # noqa: RUF001
        ("classes 10,12,15", {"10", "12", "15"}),
        ("9.50 and 09", {"9.5", "9"}),
        ("no number", set()),
    ],
)
def test_numbers_are_read_the_same_in_both_scripts(text: str, expected: set[str]) -> None:
    assert numbers_in(text) == expected


# --- Splitting --------------------------------------------------------------------------


def test_a_short_clause_is_not_lost_when_a_sentence_is_split() -> None:
    claims = extract_atomic_claims(
        {
            "segments": [
                {"text": "The app plans homework time, and doctors approve.", "segment_id": "s"}
            ]
        }
    )
    assert "doctors approve" in " ".join(c["statement"] for c in claims)
