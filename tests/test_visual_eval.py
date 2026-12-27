"""The test of the picture checker: data, spending limits and scoring. No real call is made."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest
from scripts import visual_eval as ev

from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.visuals.judge import Picture
from vp.visuals.vision_model import MODELS, ask

RUN = "run_test_a"


@pytest.fixture
def work(tmp_path: Path) -> Path:
    for case in ev.cases():
        folder = tmp_path / "frames" / case.picture
        folder.mkdir(parents=True, exist_ok=True)
        for n in range(3):
            (folder / f"frame_{n}.jpg").write_bytes(f"{case.picture}-{n}".encode())
    return tmp_path


@pytest.fixture
def approved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "approvals"
    folder.mkdir()
    (folder / f"{RUN}.json").write_text(
        json.dumps(
            {
                "provider": "openai", "max_budget_minor": 100, "currency": "USD",
                "purpose": "picture checker", "approved_by": "pytest",
                "expires_at": "2999-01-01T00:00:00+00:00",
            }
        )
    )  # fmt: skip
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(folder))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-real")
    return folder


def _answer(request: httpx.Request) -> httpx.Response:
    """Says 'fits' to everything, in the shape of an OpenAI reply."""
    body = json.loads(request.content)
    text = "\n".join(p["text"] for p in body["messages"][0]["content"] if p["type"] == "text")
    ids = [
        line.split("id: ")[1]
        for line in text.splitlines()
        if line.startswith(("Item id", "Clip id"))
    ]
    good = {"shows": "thing", "different_thing": False, "against_words": False,
            "text_card": False, "brand": False, "reason": "ok"}  # fmt: skip
    rows = [{"id": json.loads(i)} | good for i in ids]
    reply = json.dumps({"items": rows, "clips": rows})
    return httpx.Response(
        200,
        json={
            "model": body["model"],
            "choices": [{"message": {"content": reply}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 200},
        },
    )


def _spent() -> int:
    return int(shared.status(400, 300)["total_minor"])


def test_the_test_set_is_complete() -> None:
    found = ev.cases()
    assert len({c.id for c in found}) == len(found)
    assert sum(c.kind == "real" for c in found) == 35
    assert {c.id for c in found if c.known_bad} == {"C6", "H4", "H6", "W4", "W6", "T1", "T2"}
    real = {c.id for c in found if c.kind == "real"}
    assert all(c.picture in real for c in found if c.kind in ("near", "far", "good"))
    assert sum(c.lang == "ur" for c in found) >= 8
    assert sum(c.lead == "no" for c in found) >= 35 > sum(c.kind == "far" for c in found)


def test_shots_follow_each_other_without_gap_or_overlap() -> None:
    for video in ev._load("real_shots.json")["videos"]:
        ends = [s["end"] for s in video["shots"]]
        assert [s["start"] for s in video["shots"]] == [0.0, *ends[:-1]]
        words = " ".join(s["words"] for s in video["shots"])
        assert words[0].isupper() and words.endswith(".")


def test_groups_hold_every_case_once_and_no_picture_twice() -> None:
    groups = ev.batches(ev.cases())
    assert sorted(c.id for g in groups for c in g) == sorted(c.id for c in ev.cases())
    for group in groups:
        assert len({c.picture for c in group}) == len(group) <= ev.BATCH
    assert groups == ev.batches(ev.cases())


def test_the_worst_case_stays_under_one_dollar(work: Path) -> None:
    found = ev.cases()
    big = {i: Picture(i, (b"x" * 60_000,) * 3) for i in ev.load_pictures(work, found)}
    todo = ev.rounds(sorted(MODELS), ["gpt-6-luna"])
    assert sum(ev.worst_cents(MODELS[m], found, big) for m, _ in todo) <= 100


def test_run_refuses_without_the_owners_labels(work: Path, approved: Path, monkeypatch) -> None:
    monkeypatch.setattr(ev, "OWNER_LABELS", work / "none.json")
    with pytest.raises(SystemExit, match="labels"):
        ev.main(["run", "--work", str(work), "--run-id", RUN, "--models", "gpt-6-luna"])
    assert _spent() == 0


def test_run_refuses_without_an_approval_and_above_the_limit(work: Path, monkeypatch) -> None:
    labels = work / "labels.json"
    labels.write_text(
        json.dumps({"labels": {c.id: {"answer": "yes"} for c in ev.cases() if c.kind == "real"}})
    )
    monkeypatch.setattr(ev, "OWNER_LABELS", labels)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(work / "nothing"))
    with pytest.raises(SystemExit, match="approval"):
        ev.main(["run", "--work", str(work), "--run-id", RUN, "--models", "gpt-6-luna"])
    with pytest.raises(SystemExit, match="worst case"):
        ev.main(["run", "--work", str(work), "--run-id", RUN, "--max-cents", "5"])
    assert _spent() == 0


def test_a_round_is_counted_and_never_paid_twice(work: Path, approved: Path) -> None:
    found = ev.cases()
    pictures = ev.load_pictures(work, found)
    model = MODELS["gpt-6-luna"]
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return _answer(request)

    transport = httpx.MockTransport(handler)
    first = ev.run_round(model, 1, found, pictures, work, run_id=RUN, transport=transport)
    assert {v.verdict for v in first.values()} == {"fits"} and len(first) == len(found)
    spent, sent = _spent(), len(calls)
    assert spent == ev.worst_cents(model, found, pictures) == sent  # one cent a call
    ev.run_round(model, 1, found, pictures, work, run_id=RUN, transport=transport)
    assert (_spent(), len(calls)) == (spent, sent)
    folder = work / "replies" / "gpt-6-luna_1"
    assert ev.real_dollars(folder, model) == round(sent * (1000 * 0.10 + 200 * 0.50) / 1e6, 4)


def test_a_call_without_an_answer_is_not_sent_again(work: Path, approved: Path) -> None:
    found = ev.cases()
    pictures = ev.load_pictures(work, found)

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no answer")

    def go(handler) -> None:
        ev.run_round(MODELS["gpt-6-luna"], 1, found, pictures, work, run_id=RUN,
                     transport=httpx.MockTransport(handler))  # fmt: skip

    with pytest.raises(PipelineFailure):
        go(broken)
    with pytest.raises(SystemExit, match="not sent again"):
        go(_answer)


def test_gemini_gets_the_same_question(approved: Path) -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(
            json.loads(request.content), url=str(request.url), key=request.headers["x-goog-api-key"]
        )
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": "{}"}]}}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 2, "thoughtsTokenCount": 3},
        })  # fmt: skip

    reply = ask(MODELS["gemini-3.5-flash-lite"], ["question", b"frame"], run_id=RUN, purpose="t",
                transport=httpx.MockTransport(handler))  # fmt: skip
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("{}", 10, 5)
    parts = seen["contents"][0]["parts"]
    assert parts[0] == {"text": "question"}
    assert base64.b64decode(parts[1]["inlineData"]["data"]) == b"frame"
    assert "key" not in seen["url"].split("?")[-1]


def _verdicts(right: dict[str, str]) -> dict[str, str]:
    return {k: "fits" if v == "yes" else "wrong" for k, v in right.items()}


def test_scoring_follows_the_agreed_limits() -> None:
    found = ev.cases()
    right = ev.truth(found, {c.id: c.lead for c in found if c.kind == "real"})
    perfect = _verdicts(right)
    assert ev.score(found, right, perfect)["passes"]
    assert not ev.score(found, right, perfect | {"H4": "fits"})["passes"]  # one known bad shot
    assert ev.score(found, right, perfect | {"N1": "fits"})["passes"]  # one of 37 bad shots
    assert not ev.score(found, right, perfect | {"N1": "fits", "N2": "fits"})["passes"]
    everything = ev.score(found, right, dict.fromkeys(perfect, "wrong"))
    assert not everything["passes"] and everything["good_rejected"] == 1.0
    silent = ev.score(found, right, {})
    assert not silent["passes"] and len(silent["unchecked"]) == len(found)


def test_the_owner_decides_the_real_shots() -> None:
    found = ev.cases()
    owner = {c.id: "yes" for c in found if c.kind == "real"} | {"C1": "no", "C2": "unsure"}
    right = ev.truth(found, owner)
    assert (right["C1"], right["C2"], right["N1"]) == ("no", "unsure", "no")
    assert "C2" not in ev.score(found, right, {})["good_lost"]
    with pytest.raises(ValueError, match="not complete"):
        ev.score(found, ev.truth(found, {}), {})


def test_the_owners_saved_answers_are_complete_and_a_dispute_stays_strict() -> None:
    found = ev.cases()
    right = ev.truth(found, ev.owner_answers())
    assert "open" not in right.values()
    perfect = ev.score(found, right, _verdicts(right))
    assert perfect["passes"] and perfect["known_bad_disputed"] == []
    assert (perfect["bad"], perfect["good"]) == (40, 28)
    # If a person accepts a shot that is on the list of faults, it must still be rejected.
    right["W4"] = "yes"
    result = ev.score(found, right, _verdicts(right))
    assert result["known_bad_disputed"] == ["W4"]
    assert result["known_bad_passed"] == ["W4"] and not result["passes"]
    assert ev.score(found, right, _verdicts(right) | {"W4": "wrong"})["passes"]


def test_pasted_answers_must_be_complete() -> None:
    ids = [c.id for c in ev.cases() if c.kind == "real"]
    text = "Picture labels, 35 of 35 answered\n" + "\n".join(f"{i}=yes" for i in ids)
    noted = text.replace("C6=yes", "C6=no  # not a kitchen")
    assert ev.read_owner_text(noted)["C6"] == {"answer": "no", "note": "not a kitchen"}
    for broken in (
        text.replace("W3=yes", "W3=open"),
        text.replace("W3=yes\n", ""),
        text + "\nC1=no",
    ):
        with pytest.raises(ValueError):
            ev.read_owner_text(broken)
