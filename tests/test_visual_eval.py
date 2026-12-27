"""The test of the picture checker: data, spending limits and scoring. No real call is made."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from scripts import visual_eval as ev

from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.visuals.judge import Picture
from vp.visuals.vision_model import MODELS, MaybePaid, Refused, VisionModel, ask

RUN = "run_test_a"
LUNA = MODELS["gpt-6-luna"]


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
                "provider": "openrouter", "max_budget_minor": 250, "currency": "USD",
                "purpose": "picture checker", "approved_by": "pytest",
                "expires_at": "2999-01-01T00:00:00+00:00",
            }
        )
    )  # fmt: skip
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(folder))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-not-real")
    return folder


def _ids(body: dict) -> list[str]:
    texts = [p["text"] for p in body["messages"][0]["content"] if p["type"] == "text"]
    lines = [line for text in texts for line in text.splitlines()]
    return [json.loads(x.split("id: ")[1]) for x in lines if x.startswith(("Item id", "Clip id"))]


Judge = Callable[[str, str], bool]


def _answer(request: httpx.Request, fits: Judge = lambda model, item: True, **changes):
    """A reply in OpenRouter's shape."""
    body = json.loads(request.content)
    rows = [
        {"id": i, "shows": "thing", "different_thing": not fits(body["model"], i),
         "against_words": False, "text_card": False, "brand": False, "reason": "ok"}
        for i in _ids(body)
    ] or [{"id": "trial", "colours": ["Red", "green", "blue"]}]  # fmt: skip
    payload = {
        "id": "gen-1",
        "model": body["model"],
        "choices": [{"message": {"content": json.dumps({"items": rows, "clips": rows})},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 200, "cost": 0.0002},
    }  # fmt: skip
    return httpx.Response(200, json=payload | changes)


def _right() -> dict[str, str]:
    return ev.truth(ev.cases(), ev.owner_answers())


def _sees(right: dict[str, str]) -> Judge:
    return lambda model, item: right.get(item) == "yes"


def _command(name: str, work: Path, handler, *more: str) -> None:
    ev.main([name, "--work", str(work), "--run-id", RUN, *more],
            transport=httpx.MockTransport(handler))  # fmt: skip


def _run(work: Path, handler) -> None:
    """The trial calls and then the test, as on the day itself."""
    _command("trial", work, handler)
    _command("run", work, handler)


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


def test_round_two_has_another_order_and_no_two_items_meet_again() -> None:
    found = ev.cases()
    first, second = ev.batches(found, 1), ev.batches(found, 2)
    assert sorted(c.id for g in second for c in g) == sorted(c.id for c in found)
    pairs = [
        {(a.id, b.id) for g in r for a in g for b in g if a.id < b.id} for r in (first, second)
    ]
    assert pairs[0] and not pairs[0] & pairs[1]
    assert all(len({c.picture for c in g}) == len(g) <= ev.BATCH for g in second)
    assert second == ev.batches(found, 2)
    ids = [c.picture for c in found]
    one, two = (ev.picture_groups(sorted(set(ids)), n) for n in (1, 2))
    assert sorted(i for g in two for i in g) == sorted(i for g in one for i in g)
    assert max(len(set(a) & set(b)) for a in one for b in two) <= 2


def test_the_worst_case_of_both_rounds_stays_under_the_limit(work: Path) -> None:
    found = ev.cases()
    big = {i: Picture(i, (b"x" * 60_000,) * 3) for i in ev.load_pictures(work, found)}
    total = sum(ev.worst_cents(m, found, big, n) for m in MODELS.values() for n in ev.ROUNDS)
    assert 0 < total <= 250


def test_run_refuses_without_the_owners_labels(work: Path, approved: Path, monkeypatch) -> None:
    monkeypatch.setattr(ev, "OWNER_LABELS", work / "none.json")
    with pytest.raises(SystemExit, match="labels"):
        ev.main(["run", "--work", str(work), "--run-id", RUN])
    assert _spent() == 0


def test_run_refuses_without_an_approval_and_above_the_limit(work: Path, monkeypatch) -> None:
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(work / "nothing"))
    with pytest.raises(SystemExit, match="approval"):
        ev.main(["run", "--work", str(work), "--run-id", RUN])
    with pytest.raises(SystemExit, match="worst case"):
        ev.main(["run", "--work", str(work), "--run-id", RUN, "--max-cents", "5"])
    assert _spent() == 0


# --- one call through OpenRouter ----------------------------------------------------------------


def _ask(handler, model: VisionModel = LUNA):
    return ask(model, ["question", b"frame"], run_id=RUN, purpose="t",
               transport=httpx.MockTransport(handler))  # fmt: skip


@pytest.mark.parametrize("model", MODELS.values(), ids=lambda m: m.name)
def test_the_maker_is_fixed_and_the_data_stays_private(approved: Path, model: VisionModel) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _answer(request, model=model.dated)

    reply = _ask(handler, model)
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    assert body["model"] == model.slug and "models" not in body
    assert body["provider"] == {
        "only": [model.maker],
        "allow_fallbacks": False,
        "data_collection": "deny",
        "require_parameters": True,
        "max_price": {"prompt": model.input_usd, "completion": model.output_usd},
    }
    assert body["max_tokens"] == model.max_output_tokens
    assert body["messages"][0]["content"][1]["image_url"]["url"].startswith(
        "data:image/jpeg;base64"
    )
    assert (reply.input_tokens, reply.output_tokens, reply.cost_usd) == (1000, 200, 0.0002)


@pytest.mark.parametrize(
    ("usage", "booked"),
    [
        ({"cost": 0.02}, 3),  # 2.11 cents with the fee
        ({"cost": 0.0001}, 1),
        ({"cost": 0.5}, 53),  # more than the reserve: what was really paid counts
        ({"cost": 0}, None),
        ({"cost": "0.02"}, None),
        ({"cost": True}, None),
        ({"cost": 0.02, "is_byok": True}, None),
        ({}, None),
        (None, None),
    ],
)
def test_the_reported_cost_is_booked_or_the_reserve_stays(approved, usage, booked) -> None:
    model = MODELS["gpt-6.1-terra"]
    reserve = model.reserve_minor(["question", b"frame"])
    assert reserve > 1
    reply = _ask(lambda r: _answer(r, usage=usage), model)
    assert reply.booked_minor == _spent() == (booked or reserve)


def test_a_cost_header_from_outside_is_not_believed(approved: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        reply = _answer(request, usage={})
        reply.headers["x-cost-minor"] = "0"
        return reply

    model = MODELS["gpt-6.1-terra"]
    assert _ask(handler, model).booked_minor == model.reserve_minor(["question", b"frame"])


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 429])
def test_a_refusal_costs_nothing(approved: Path, status: int) -> None:
    with pytest.raises(Refused, match="too busy"):
        _ask(lambda r: httpx.Response(status, json={"error": {"message": "too busy"}}))
    assert _spent() == 0


@pytest.mark.parametrize("status", [302, 408, 500, 502, 503, 524])
def test_an_unclear_error_keeps_the_reserve(approved: Path, status: int) -> None:
    model = MODELS["gpt-6.1-terra"]
    with pytest.raises(MaybePaid):
        _ask(lambda r: httpx.Response(status, json={"error": {"message": "x"}}), model)
    assert _spent() == model.reserve_minor(["question", b"frame"])


@pytest.mark.parametrize(
    "changes",
    [
        {"model": "openai/gpt-6-luna-pro"},
        {"model": None},
        {"choices": []},
        {"error": {"code": 502, "message": "provider stopped"}},
        {"choices": [{"error": {"message": "x"}, "finish_reason": "error"}]},
    ],
)
def test_a_wrong_model_or_a_broken_answer_is_paid_and_refused(approved, changes) -> None:
    with pytest.raises(MaybePaid):
        _ask(lambda r: _answer(r, **changes))
    assert _spent() == 1


def test_an_answer_that_is_not_json_keeps_the_reserve(approved: Path) -> None:
    with pytest.raises(MaybePaid):
        _ask(lambda r: httpx.Response(200, content=b"<html>"))
    assert _spent() == 1


# --- a whole round ------------------------------------------------------------------------------


def test_a_round_is_counted_and_never_paid_twice(work: Path, approved: Path) -> None:
    found = ev.cases()
    pictures = ev.load_pictures(work, found)
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return _answer(request)

    def go() -> dict:
        return ev.run_round(LUNA, 1, found, pictures, work, run_id=RUN,
                            transport=httpx.MockTransport(handler))  # fmt: skip

    assert {v.verdict for v in go().values()} == {"fits"}
    spent, sent = _spent(), len(calls)
    assert spent == ev.worst_cents(LUNA, found, pictures) == sent == ev.Wallet(work, 0).spent()
    go()
    assert (_spent(), len(calls)) == (spent, sent)
    cost = ev.dollars(work, "gpt-6-luna", 1)
    assert cost["round"] == pytest.approx(sent * 0.0002 * 1.055)
    assert cost["minute"] == pytest.approx(17 * 0.0002 * 1.055 * (5 / 37 + 9 / 69))


def test_a_lost_answer_is_not_sent_again(work: Path, approved: Path) -> None:
    found = ev.cases()
    pictures = ev.load_pictures(work, found)
    calls: list[int] = []

    def broken(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        raise httpx.ReadTimeout("no answer")

    for _ in range(2):
        with pytest.raises(ev.RoundStopped, match="not sent again"):
            ev.run_round(LUNA, 1, found, pictures, work, run_id=RUN,
                         transport=httpx.MockTransport(broken))  # fmt: skip
    assert len(calls) == 1 and _spent() == ev.Wallet(work, 0).spent() == 1


def test_a_refused_call_and_our_own_stop_can_go_on_later(work: Path, approved, monkeypatch) -> None:
    found = ev.cases()
    pictures = ev.load_pictures(work, found)

    def go(handler) -> dict:
        return ev.run_round(LUNA, 1, found, pictures, work, run_id=RUN,
                            transport=httpx.MockTransport(handler))  # fmt: skip

    with pytest.raises(Refused):
        go(lambda r: httpx.Response(429, json={"error": {"message": "wait"}}))
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    with pytest.raises(PipelineFailure):
        go(_answer)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    assert len(go(_answer)) == len(found)


def test_the_test_stops_at_its_own_limit(work: Path, approved: Path) -> None:
    found = ev.cases()
    with pytest.raises(SystemExit, match="next call may take"):
        ev.run_round(LUNA, 1, found, ev.load_pictures(work, found), work, run_id=RUN, max_cents=3,
                     transport=httpx.MockTransport(_answer))  # fmt: skip
    assert _spent() == 3


# --- choosing (RULE.md) -------------------------------------------------------------------------


def _save(work: Path, name: str, number: int, fits: Judge, cost: float = 0.01) -> None:
    folder = ev.round_folder(work, name, number)
    folder.mkdir(parents=True)
    rows = {c.id: {"verdict": "fits" if fits(name, c.id) else "wrong"} for c in ev.cases()}
    (folder / "result.json").write_text(json.dumps(rows))
    call = {"reply": "", "input": 1, "output": 1, "cost_usd": cost, "booked": 2, "cut_off": False}
    (folder / "judge_0.json").write_text(json.dumps(call))


def _winner(work: Path) -> dict:
    return ev.decide_winner(work, ev.cases(), _right())


def test_the_cheapest_model_that_passes_both_rounds_wins(tmp_path: Path) -> None:
    good, bad = _sees(_right()), lambda model, item: True
    _save(tmp_path, "gpt-6-luna", 1, good, 0.01)
    _save(tmp_path, "gpt-6-luna", 2, bad, 0.01)  # lucky once
    _save(tmp_path, "gemini-3.5-flash-lite", 1, good, 0.03)
    _save(tmp_path, "gemini-3.5-flash-lite", 2, good, 0.03)
    _save(tmp_path, "gpt-6.1-terra", 1, good, 0.09)
    _save(tmp_path, "gpt-6.1-terra", 2, good, 0.09)
    assert _winner(tmp_path) == {"winner": "gemini-3.5-flash-lite", "rounds": [1, 2]}


def test_the_named_pair_is_tried_only_when_no_model_passes(tmp_path: Path) -> None:
    right = _right()
    good = _sees(right)
    wrong = sorted(k for k, v in right.items() if v == "no")
    # Each lets other bad clips through; together they let none through.
    _save(tmp_path, "gpt-6-luna", 1, lambda m, i: good(m, i) or i in wrong[:5])
    _save(tmp_path, "claude-haiku-5.5", 1, lambda m, i: good(m, i) or i in wrong[5:10])
    end = _winner(tmp_path)
    assert (end["winner"], end["rounds"]) == ("gpt-6-luna + claude-haiku-5.5", [1])
    assert "Weaker proof" in ev.report(tmp_path, ev.cases(), right)
    _save(tmp_path, "gpt-6-luna", 2, lambda m, i: True)
    _save(tmp_path, "claude-haiku-5.5", 2, lambda m, i: True)
    assert _winner(tmp_path)["winner"] is None  # the pair fails in round 2


def test_round_two_alone_does_not_help_a_model_that_failed_round_one(tmp_path: Path) -> None:
    good = _sees(_right())
    _save(tmp_path, "gpt-6-luna", 1, lambda m, i: True)
    _save(tmp_path, "gpt-6-luna", 2, good)
    assert _winner(tmp_path)["winner"] is None
    _save(tmp_path, "claude-haiku-5.5", 2, good)
    assert _winner(tmp_path)["winner"] is None  # the pair needs round 1 as well
    _save(tmp_path, "claude-haiku-5.5", 1, good, 0.01)
    assert _winner(tmp_path)["winner"] == "claude-haiku-5.5"


def test_another_pair_or_an_unfinished_round_never_wins(tmp_path: Path) -> None:
    good = _sees(_right())
    _save(tmp_path, "gemini-3.5-flash-lite", 1, good)
    _save(tmp_path, "gpt-6.1-terra", 1, good)
    ev.round_folder(tmp_path, "gpt-6.1-terra", 2).mkdir(parents=True)
    assert _winner(tmp_path)["winner"] is None
    text = ev.report(tmp_path, ev.cases(), _right())
    assert "No model passes" in text and "| gpt-6.1-terra | 2 | **not finished**" in text


def test_nothing_may_change_after_the_first_paid_call(work: Path, approved, monkeypatch) -> None:
    def turned_away(request: httpx.Request) -> httpx.Response:
        return httpx.Response(402, json={"error": {"message": "no credit"}})

    _command("trial", work, _answer)
    renamed = replace(LUNA, dated="openai/gpt-6-luna-20270101")
    monkeypatch.setitem(MODELS, LUNA.name, renamed)  # a repair of the connection: allowed
    _command("run", work, turned_away)
    ev.main(["report", "--work", str(work)])
    with monkeypatch.context() as patch:  # the test has begun: no more repairs
        patch.setitem(MODELS, LUNA.name, LUNA)
        with pytest.raises(SystemExit, match="first paid call"):
            _command("run", work, _answer)
    for name, value in (("MAX_GOOD_REJECTED", 0.5), ("THINKING", {"effort": "high"})):
        with monkeypatch.context() as patch:
            patch.setattr(ev, name, value)
            for command in (["trial", "--run-id", RUN], ["run", "--run-id", RUN], ["report"]):
                with pytest.raises(SystemExit, match="first paid call"):
                    ev.main([command[0], "--work", str(work), *command[1:]])


# --- the trial calls ----------------------------------------------------------------------------


def test_the_trial_is_small_and_has_nothing_from_the_test(work: Path) -> None:
    parts = ev.trial_parts(work)
    pictures = [p for p in parts if isinstance(p, bytes)]
    assert len(pictures) == 3 and all(p.startswith(b"\xff\xd8") for p in pictures)
    text = " ".join(p for p in parts if isinstance(p, str))
    assert "different_thing" not in text and not any(c.line.words in text for c in ev.cases())
    assert ev.trial_cents(work) <= 8


def test_the_test_waits_for_every_trial_and_a_trial_is_paid_once(work, approved, capsys) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content)["model"])
        return _answer(request)

    with pytest.raises(SystemExit, match="no trial call has worked yet for gpt-6-luna, claude"):
        _command("run", work, handler)
    assert not calls
    for _ in range(2):
        _command("trial", work, handler)
    assert calls == [m.slug for m in MODELS.values()]
    assert _spent() == ev.Wallet(work, 0).spent() == ev.trial_cents(work) == 4
    with pytest.raises(SystemExit, match="no failed trial"):
        _command("trial", work, handler, "--again", "gpt-6-luna")
    assert (
        "claude-haiku-5.5: trial worked, 1000 tokens in, 200 out, $0.0002"
        in capsys.readouterr().out
    )


def _broken(**changes) -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: _answer(request, **changes)


def _says(text: str, finish: str = "stop") -> dict:
    return {"choices": [{"message": {"content": text}, "finish_reason": finish}]}


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("no answer")


GOOD = json.dumps({"clips": [{"id": "trial", "colours": ["red", "green", "blue"]}]})
USAGE = {"prompt_tokens": 1000, "completion_tokens": 200, "cost": 0.0002}


@pytest.mark.parametrize(
    ("handler", "why", "booked"),
    [
        (_timeout, "", 1),
        (lambda r: httpx.Response(404, json={"error": {"message": "no maker"}}), "no maker", 0),
        (_broken(model="openai/gpt-6-luna-pro"), "answered by", 1),
        (_broken(usage={}), "no usable cost", 1),
        (_broken(usage=USAGE | {"cost": 0.05}), "more than our worst case", 6),
        (_broken(usage=USAGE | {"prompt_tokens": 9000}), "9000 input tokens", 1),
        (_broken(**_says("Red, green and blue.")), "cannot be read", 1),
        (_broken(**_says(GOOD.replace("green", "black"))), "did not arrive", 1),
        (_broken(**_says(GOOD, "length")), "length limit", 1),
    ],
)
def test_a_failed_trial_stops_the_others_and_is_not_repeated(
    work: Path, approved: Path, handler, why: str, booked: int
) -> None:
    calls: list[int] = []

    def counted(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return handler(request)

    for _ in range(2):
        with pytest.raises(SystemExit, match=f"gpt-6-luna FAILED.*{why}.*other models wait"):
            _command("trial", work, counted)
    assert len(calls) == 1 and _spent() == ev.Wallet(work, 0).spent() == booked
    with pytest.raises(SystemExit, match="no trial call has worked"):
        _command("run", work, _answer)
    _command("trial", work, _answer, "--again", "gpt-6-luna")  # after a repair
    assert _spent() == ev.Wallet(work, 0).spent() == booked + 4  # the failed one still counts


def test_a_crash_in_a_trial_is_a_failed_trial(work: Path, approved: Path) -> None:
    class PowerCut(BaseException):
        pass

    def dies(request: httpx.Request) -> httpx.Response:
        raise PowerCut

    with pytest.raises(PowerCut):
        _command("trial", work, dies)
    with pytest.raises(SystemExit, match="gpt-6-luna FAILED: sent, no answer saved"):
        _command("trial", work, _answer)
    assert _spent() == ev.Wallet(work, 0).spent() == 1


def test_trials_never_push_the_test_above_its_limit(work: Path, approved: Path) -> None:
    folder = work / "replies" / "trial"
    folder.mkdir(parents=True)
    lost = {"ok": False, "why": "x", "booked": 240}
    (folder / "gpt-6-luna_1.json").write_text(json.dumps(lost))
    with pytest.raises(SystemExit, match="above 250 cents"):
        _command("trial", work, _answer, "--again", "gpt-6-luna")
    assert _spent() == 0


# --- the rehearsal ------------------------------------------------------------------------------


def test_only_models_that_pass_round_one_and_the_pair_run_again(
    work: Path, approved: Path, capsys
) -> None:
    right = _right()
    good = _sees(right)
    calls: Counter[str] = Counter()

    def handler(request: httpx.Request) -> httpx.Response:
        name = json.loads(request.content)["model"]
        calls[name] += 1
        return _answer(request, lambda m, i: good(m, i) or "luna" in m or "gemini" in m)

    _run(work, handler)
    # One trial call each; then 14 calls a round. Luna fails round 1 and goes on for the pair.
    assert calls == {"openai/gpt-6-luna": 29, "anthropic/claude-haiku-5.5": 29,
                     "google/gemini-3.5-flash-lite": 15, "openai/gpt-6.1-terra": 29}  # fmt: skip
    text = capsys.readouterr().out
    assert "gemini-3.5-flash-lite, round 2: not needed" in text
    assert "| gpt-6-luna | 2 (only for the pair) |" in text
    assert "Winner by the rule: claude-haiku-5.5" in text
    assert _spent() == 102 == ev.Wallet(work, 0).spent()  # one cent a call


CRASH = """
import json, os, sys
from pathlib import Path
import httpx
from vp.ledger import shared
root = Path(sys.argv[1]); stop_at = int(sys.argv[2])
shared.SPEND_DB_PATH = root / "spend.db"
sys.path[:0] = [sys.argv[3], sys.argv[3] + "/tests"]
import test_visual_eval as t
for name in t.ev.MODELS.keys() - set(t.ev.PAIR):
    del t.ev.MODELS[name]  # two models are enough here, and quicker
if not shared.SPEND_DB_PATH.exists():
    shared.init(by="pytest")
log = root / "service.log"
fits = t._sees(t._right())
def service(request):
    with log.open("a") as out:
        out.write(request.headers["idempotency-key"] + "\\n")
    if len(log.read_text().splitlines()) == stop_at:
        os._exit(9)  # the service has the call and this computer goes down
    return t._answer(request, fits)
t._run(root, service)
print("TOTAL", t._spent(), t.ev.Wallet(root, 0).spent())
"""


def test_a_crash_and_a_restart_never_pay_twice(work: Path, approved: Path) -> None:
    """Two real processes. The first dies while Haiku's 6th call is on its way."""
    script = work / "crash.py"
    script.write_text(CRASH, encoding="utf-8")
    root = Path(__file__).resolve().parents[1]

    def start(stop_at: int) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), str(work), str(stop_at), str(root)],
            capture_output=True, text=True, timeout=300, cwd=root, env=dict(os.environ),
        )  # fmt: skip

    assert start(22).returncode == 9
    again = start(0)
    assert again.returncode == 0, again.stderr[-2000:]
    keys = (work / "service.log").read_text().splitlines()
    assert len(keys) == len(set(keys)) == 2 + 14 + 6 + 14 + 14  # nothing was sent twice
    assert "claude-haiku-5.5, round 1: NOT FINISHED" in again.stdout
    assert "Winner by the rule: gpt-6-luna" in again.stdout
    assert f"TOTAL {len(keys)} {len(keys)}" in again.stdout  # the lost call counts too


# --- scoring ------------------------------------------------------------------------------------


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
