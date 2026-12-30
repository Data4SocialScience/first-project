"""Several calls on their way at once, with real threads: every cent counted, none taken twice.

No network and no real cost. The stop in the middle is a real process that ends without warning.
"""

from __future__ import annotations

import contextvars
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from test_picture_questions import JOB, _reply, desk  # noqa: F401
from test_small_costs_are_added_up import _booked, _in_the_record
from vp.db.session import make_engine
from vp.failures import FailureType, PipelineFailure
from vp.ledger import booking, shared
from vp.ledger.service import LedgerService
from vp.profiles.targets import load_targets_document, resolve_targets
from vp.providers.http import ProviderHTTPClient
from vp.stages import current_text_stage
from vp.visuals import picture_questions

ROOT = Path(__file__).resolve().parents[1]
AT_ONCE = 4
WAIT_S = 30  # a test that hangs fails here


def _question(request: httpx.Request) -> str:
    found = re.search(r"question [\w-]+", request.content.decode())
    assert found
    return found.group()


def _answer_with(desk, handler) -> None:  # noqa: F811
    desk.ctx.extra["http_transport"] = httpx.MockTransport(handler)


def _exact_cents(entries) -> float:
    notes = [re.search(r"exact cost (\d+) millionths", entry.evidence or "") for entry in entries]
    return sum(int(note[1]) for note in notes if note) / 1_000_000


def test_calls_overlap_and_the_sum_stays_exact(desk) -> None:  # noqa: F811
    luck = random.Random(4)
    together = threading.Barrier(AT_ONCE)

    def handler(request: httpx.Request) -> httpx.Response:
        together.wait(WAIT_S)  # goes on only when four calls really are on their way
        time.sleep(luck.random() / 50)
        return _reply(_question(request), usage={"cost": luck.choice([0.0001, 0.0025, 0.0093])})

    def ask(number: int) -> None:
        assert desk.ask(f"question {number}") == (200, f"question {number}")
        with booking.held():
            settled = [entry for entry in desk.entries() if entry.state == "SETTLED"]
            exact, booked = _exact_cents(settled), sum(e.settled_minor for e in settled)
            assert exact <= booked < exact + 1

    _answer_with(desk, handler)
    step = current_text_stage.set("stock")
    with ThreadPoolExecutor(AT_ONCE) as pool:
        calls = [
            pool.submit(contextvars.copy_context().run, ask, number)
            for number in range(10 * AT_ONCE)
        ]
    current_text_stage.reset(step)
    assert [call.result() for call in calls] == [None] * len(calls)
    entries = desk.entries()
    assert len(entries) == 10 * AT_ONCE and {entry.state for entry in entries} == {"SETTLED"}
    record = _in_the_record()
    assert all(record[entry.id] == ("SETTLED", entry.settled_minor) for entry in entries)
    assert {entry.stage for entry in entries} == {"stock"}
    approval = Path(os.environ["VP_RUN_APPROVALS_DIR"]) / f"{JOB}.json"
    assert json.loads(approval.read_text(encoding="utf-8"))["spent_minor"] == _booked(desk)


@pytest.mark.parametrize("left", [1, 3])
def test_the_last_cents_are_never_given_twice(desk, monkeypatch, left: int) -> None:  # noqa: F811
    monkeypatch.setattr(picture_questions, "MOST_FOR_A_VIDEO", left)
    monkeypatch.setattr(picture_questions, "KEPT_FOR_THE_LAST_LOOK", 0)
    askers = 12
    start, others_done = threading.Barrier(askers), threading.Event()
    sent: list[str] = []
    empty: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(_question(request))
        assert others_done.wait(WAIT_S)  # no answer before all others have looked for money
        return _reply(usage={"cost": 0.0093})

    def ask(number: int) -> str:
        start.wait(WAIT_S)
        text = desk.ask(f"question {number}")[1]
        if not text:
            empty.append(number)
            if len(empty) == askers - left:
                others_done.set()
        return text

    _answer_with(desk, handler)
    with ThreadPoolExecutor(askers) as pool:
        answers = list(pool.map(ask, range(askers)))
    assert len(sent) == len(desk.entries()) == left
    assert sum(1 for text in answers if text) == left
    assert _booked(desk) == left


@pytest.mark.parametrize("limit", ["run", "video", "day"])
def test_only_one_of_four_gets_the_last_money(desk, targets, limit: str) -> None:  # noqa: F811
    """What the owner approved for the run, the limit of a video, the limit of the day.

    Whoever passes the limit of the day also turns the kill switch on, so that one stops the rest.
    """
    cost = 60
    approval = Path(os.environ["VP_RUN_APPROVALS_DIR"]) / f"{JOB}.json"
    if limit == "run":
        approval.write_text(approval.read_text(encoding="utf-8").replace("1000", "100"), "utf-8")
    elif limit == "video":
        cost = targets.cost_cap_long_minor // 2 + 1
    else:
        day = LedgerService.for_job(JOB)._owner_daily_limits()[0]
        shared.reserve(
            entry_key="another video", job_id="other", provider_id="x",
            amount_minor=day - cost - 1, daily_cap_minor=day,
        )  # fmt: skip
    start, others_done = threading.Barrier(AT_ONCE), threading.Event()
    refused: list[FailureType] = []  # in this order: the booking lets one in at a time
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(str(request.url))
        assert others_done.wait(WAIT_S)
        return httpx.Response(200, json={}, headers={"x-cost-minor": str(cost)})

    def pay(number: int) -> None:
        # Every question makes its own client, as in a real run; they share one record.
        client = ProviderHTTPClient(
            allowed_hosts=("api.example.com",), run_id=JOB, transport=httpx.MockTransport(handler)
        )
        start.wait(WAIT_S)
        try:
            client.request(
                "POST", "https://api.example.com/x", json_body={}, estimated_minor=cost,
                idempotency_key=f"pay {number}", provider_id="example",
            )  # fmt: skip
        except PipelineFailure as exc:
            refused.append(exc.failure_type)
            if len(refused) == AT_ONCE - 1:
                others_done.set()

    with ThreadPoolExecutor(AT_ONCE) as pool:
        list(pool.map(pay, range(AT_ONCE)))
    after_the_first = FailureType.POLICY_BLOCKED if limit == "day" else FailureType.BUDGET_BLOCKED
    assert len(sent) == 1
    assert refused == [FailureType.BUDGET_BLOCKED] + [after_the_first] * (AT_ONCE - 2)
    assert shared.kill_switch_enabled() is (limit == "day")
    assert json.loads(approval.read_text(encoding="utf-8"))["spent_minor"] == cost


def test_a_lost_and_a_refused_answer_leave_the_others_booked(desk) -> None:  # noqa: F811
    together = threading.Barrier(AT_ONCE)
    answers = {
        "question late": httpx.ReadTimeout("late"),
        "question refused": httpx.Response(400, json={"error": {"message": "no"}}),
        "question unpaid": httpx.Response(402, json={"error": {"message": "no credit"}}),
        "question good": _reply("good", usage={"cost": 0.0025}),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        together.wait(WAIT_S)
        answer = answers[_question(request)]
        if isinstance(answer, Exception):
            raise answer
        return answer

    _answer_with(desk, handler)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        got = list(pool.map(desk.ask, answers))
    assert got == [(200, ""), (400, ""), (402, ""), (200, "good")]
    assert sorted(e.state for e in desk.entries()) == ["FAILED", "FAILED", "RECONCILING", "SETTLED"]
    assert _booked(desk) == 1


def test_the_same_question_is_never_sent_twice(desk) -> None:  # noqa: F811
    start, second_done = threading.Barrier(2), threading.Event()
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(_question(request))
        assert second_done.wait(WAIT_S)
        return _reply("the answer")

    def ask(_: int) -> str:
        start.wait(WAIT_S)
        text = desk.ask("question same")[1]
        second_done.set()  # only the one that was not sent can come here first
        return text

    _answer_with(desk, handler)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(ask, range(2))) == ["", "the answer"]
    assert len(sent) == len(desk.entries()) == 1
    assert desk.ask("question same") == (200, "the answer")  # and it is there afterwards


def test_a_call_that_breaks_off_counts_at_its_reserve_again(desk) -> None:  # noqa: F811
    def handler(request: httpx.Request) -> httpx.Response:
        if "broken" in _question(request):
            raise RuntimeError("the thread broke off")
        return _reply(usage={"cost": 0.0025})

    _answer_with(desk, handler)
    with pytest.raises(RuntimeError):
        desk.ask("question broken")
    assert [entry.state for entry in desk.entries()] == ["SUBMITTED"]
    desk.ask("question second")
    desk.ask("question third")
    assert _booked(desk) == 2  # their half cent, and the reserve of the broken one


def test_the_seconds_of_a_call_leave_out_the_wait_for_the_others(desk) -> None:  # noqa: F811
    on_its_way, taken = threading.Event(), threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        on_its_way.set()
        assert taken.wait(WAIT_S)
        return httpx.Response(200, content=b"file")

    client = ProviderHTTPClient(
        allowed_hosts=("api.example.com",), run_id=JOB, transport=httpx.MockTransport(handler)
    )
    with ThreadPoolExecutor(1) as pool:
        call = pool.submit(client.request, "GET", "https://api.example.com/x", estimated_minor=0)
        assert on_its_way.wait(WAIT_S)
        with booking.held():
            taken.set()
            time.sleep(1.5)  # the answer is there, but somebody else is booking
        assert call.result(WAIT_S).elapsed_s < 1


def test_while_a_page_is_read_nobody_else_calls(desk, monkeypatch) -> None:  # noqa: F811
    """A page read changes the checks of its client, so it keeps its turn to the end."""
    order: list[str] = []
    reading = threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        order.append(f"{request.url.host} sent")
        if request.url.host == "page.example.org":
            reading.set()
            time.sleep(0.2)
        order.append(f"{request.url.host} answered")
        return httpx.Response(200, content=b"text")

    client = ProviderHTTPClient(
        allowed_hosts=("api.example.com",), run_id=JOB, transport=httpx.MockTransport(handler)
    )

    def other() -> None:
        assert reading.wait(WAIT_S)
        with pytest.raises(PipelineFailure, match="allowlist"):
            client.request("GET", "https://not-allowed.example.net/x", estimated_minor=0)
        client.request("GET", "https://api.example.com/x", estimated_minor=0)

    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(other)
        client.read_public_page("https://page.example.org/a", idempotency_key="page")
        waiting.result(WAIT_S)
    assert order == [
        "page.example.org sent", "page.example.org answered",
        "api.example.com sent", "api.example.com answered",
    ]  # fmt: skip


def stop_in_the_middle(database: str, record: str) -> None:
    """Runs in its own process: four questions at once, two answered, then the power is gone."""
    shared.SPEND_DB_PATH = Path(record)
    targets = resolve_targets(
        load_targets_document(ROOT / "config" / "targets.yaml"), fmt="long_form"
    )
    session = Session(make_engine(database), expire_on_commit=False)
    LedgerService.register_for_job(JOB, LedgerService(session, targets, job_id=JOB))
    together = threading.Barrier(AT_ONCE)
    answered = threading.Semaphore(0)

    def handler(request: httpx.Request) -> httpx.Response:
        together.wait(WAIT_S)
        if "open" in _question(request):
            time.sleep(10 * WAIT_S)
        return _reply(_question(request), usage={"cost": 0.0025})

    def ask(question: str) -> None:
        picture_questions.ask(
            prompt=question, images=[], idempotency_key=f"picture_judge:{question}",
            run_id=JOB, transport=httpx.MockTransport(handler),
        )  # fmt: skip
        answered.release()

    for question in ("question open-1", "question a", "question open-2", "question b"):
        threading.Thread(target=ask, args=(question,), daemon=True).start()
    if all(answered.acquire(timeout=WAIT_S) for _ in range(2)):
        os._exit(7)  # nothing is closed, nothing is tidied up
    os._exit(1)


def test_a_stop_in_the_middle_loses_no_cent_and_pays_nothing_twice(desk, sqlite_url) -> None:  # noqa: F811
    code = (
        "import sys; sys.path[:0] = sys.argv[3:]; import test_several_calls_at_once as t; "
        "t.stop_in_the_middle(sys.argv[1], sys.argv[2])"
    )
    paths = [str(ROOT / "tests"), str(ROOT / "src")]
    stopped = subprocess.run(
        [sys.executable, "-c", code, sqlite_url, str(shared.path()), *paths],
        capture_output=True, text=True, timeout=4 * WAIT_S, check=False,
    )  # fmt: skip
    assert stopped.returncode == 7, stopped.stderr[-2000:]
    states = sorted(entry.state for entry in desk.entries())
    assert states == ["SETTLED", "SETTLED", "SUBMITTED", "SUBMITTED"]

    # The job goes on: what was answered is there, what was open is neither sent nor forgotten.
    assert [desk.ask(f"question {q}")[1] for q in ("a", "b")] == ["question a", "question b"]
    assert [desk.ask(f"question {q}")[1] for q in ("open-1", "open-2")] == ["", ""]
    assert desk.sent == []
    lost = [entry for entry in desk.entries() if entry.state == "RECONCILING"]
    assert len(lost) == 2 and all(entry.reserved_minor == 1 for entry in lost)
    record = _in_the_record()
    assert all(record[entry.id] == ("RECONCILING", 1) for entry in lost)
    client = ProviderHTTPClient(allowed_hosts=(), run_id=JOB)
    assert picture_questions.booked_minor(client, JOB) == 1 + 2  # a half cent, and two reserves
    assert desk.ask("question new")[0] == 200 and len(desk.sent) == 1
