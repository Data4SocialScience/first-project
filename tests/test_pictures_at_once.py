"""The picture step with several things at once finds the same pictures with the same questions.

Every answer of the model and of the library is fake; the threads are real.
"""

from __future__ import annotations

import _thread
import contextvars
import json
import math
import os
import threading
import time
from collections import Counter
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from test_client_pictures_and_busy_library import _busy
from test_film_shows_its_subject import ABOUT, Film, _numbers
from test_picture_questions import JOB, _reply, desk  # noqa: F401
from vp.failures import FailureType, PipelineFailure
from vp.ledger import shared
from vp.ledger.estimate import OPENROUTER_CREDIT_FEE
from vp.ledger.service import LedgerService
from vp.providers import pixabay
from vp.visuals import ahead as ahead_module
from vp.visuals import picture_questions
from vp.visuals.ahead import SETTING, Ahead, BusyError, questions_at_once

WAIT_S = 30


class Watched(Film):
    """Notes how many questions and files are on their way at the same time."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, shots: int, at_once: int) -> None:
        monkeypatch.setenv(SETTING, str(at_once))
        super().__init__(monkeypatch, shots)
        self._count = threading.Lock()
        self.now: Counter[str] = Counter()
        self.most: Counter[str] = Counter()
        self.files: Counter[str] = Counter()
        self.asked: Counter[str] = Counter()
        self.pause_s = 0.01

        def request(client, method, url, **kwargs):
            self.files[url] += 1
            return self.watch("file", lambda: SimpleNamespace(status=200, body=url.encode()))

        monkeypatch.setattr(pixabay.ProviderHTTPClient, "request", request)

    def watch(self, name, work):
        with self._count:
            self.now[name] += 1
            self.most[name] = max(self.most[name], self.now[name])
        try:
            time.sleep(self.pause_s)
            return work()
        finally:
            with self._count:
                self.now[name] -= 1

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        self.asked[prompt + "".join(images)] += 1
        return self.watch("question", lambda: super(Watched, self).answer(prompt, images))

    def seen(self) -> dict:
        return {
            "questions": self.asked,
            "searches": Counter(json.dumps(url, sort_keys=True) for url in self.urls),
            "files": self.files,
            "checks": self.ctx.extra["stock_picture_checks"],
            "subject": self.metrics["subject_shown"].detail,
        }


def _easy(film: Film) -> None:
    film.marked = {1, 3, 5, 7, 9, 11}


def _weak(film: Film) -> None:
    film.own = dict.fromkeys(_numbers(12), 5)
    film.scores = dict.fromkeys(_numbers(12), 5)


def _turned_down(film: Film) -> None:
    film.wrong = set(range(10, 60)) | set(range(500, 520))
    film.not_seen = {"scene_2", "scene_9"}


def _same_wish(film: Film) -> None:
    """All shots want the same few clips."""
    for n in _numbers(12):
        film.library[f"own {'abcdefghijklmnopqrstuvwxyz'[n]}"] = film.library["beehive"]


@pytest.mark.parametrize("story", [_easy, _weak, _turned_down, _same_wish])
def test_several_at_once_choose_what_one_at_a_time_chooses(monkeypatch, story) -> None:
    found = {}
    for at_once in (1, 4):
        with monkeypatch.context() as patch:
            film = Watched(patch, 12, at_once)
            story(film)
            try:
                clips = [(c.scene_id, c.provider_clip_id, c.grade) for c in film.make()]
                rest = film.seen()
            except PipelineFailure as exc:  # too many doubtful shots: the same ones both times
                clips, rest = [exc.detail], {"questions": film.asked, "files": film.files}
            found[at_once] = (clips, rest)
            if at_once == 1:
                assert film.most == {"question": 1, "file": 1}
            else:
                assert 1 < film.most["question"] <= 4 and 1 < film.most["file"] <= 6
    assert found[1] == found[4]


def test_a_busy_model_makes_it_slower_and_not_worse(monkeypatch) -> None:
    calm = Watched(monkeypatch, 9, 1)
    wanted = [clip.provider_clip_id for clip in calm.make()]

    film = Watched(monkeypatch, 9, 4)
    monkeypatch.setattr(pixabay.time, "sleep", lambda seconds: None)
    film.pause_s = 0
    answer = film.answer

    def busy(prompt: str, images: list[str]) -> tuple[int, str]:
        with film._count:
            film.now["open"] += 1
            crowded = film.now["open"] > 1
        try:
            threading.Event().wait(0.02)
            return (429, "") if crowded else answer(prompt, images)
        finally:
            with film._count:
                film.now["open"] -= 1

    film.answer = busy
    assert [clip.provider_clip_id for clip in film.make()] == wanted
    assert film.asked == calm.asked  # every question was answered once in the end


def test_a_busy_picture_server_makes_it_slower_and_not_worse(monkeypatch) -> None:
    wanted = [clip.provider_clip_id for clip in Watched(monkeypatch, 6, 1).make()]
    film = Watched(monkeypatch, 6, 4)
    _, paused = _busy(film, monkeypatch, {"thumb-1": 2, "thumb-3": 1})
    assert [clip.provider_clip_id for clip in film.make()] == wanted
    pauses = [seconds for seconds in paused if seconds != film.pause_s]  # not those of the film
    assert pauses == list(pixabay._BUSY_WAITS_S)[: len(pauses)]


def test_without_threads_the_video_is_still_made(monkeypatch) -> None:
    wanted = [clip.provider_clip_id for clip in Watched(monkeypatch, 6, 1).make()]
    film = Watched(monkeypatch, 6, 4)

    class NoThreads(ahead_module.ThreadPoolExecutor):
        def submit(self, *args, **kwargs):
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(ahead_module, "ThreadPoolExecutor", NoThreads)
    assert [clip.provider_clip_id for clip in film.make()] == wanted
    assert film.most == {"question": 1, "file": 1}


def test_no_credit_still_stops_the_step(monkeypatch) -> None:
    film = Watched(monkeypatch, 9, 4)
    answer = film.answer
    film.answer = lambda prompt, images: (
        (402, "") if "for several shots" in prompt else answer(prompt, images)
    )
    with pytest.raises(PipelineFailure, match="no credit left"):
        film.make()


@pytest.mark.parametrize(
    ("text", "number"),
    [("", 4), ("1", 1), ("6", 6), ("99", 8), ("0", 1), ("-3", 1), ("many", 1)],
)
def test_the_setting(monkeypatch, text: str, number: int) -> None:
    monkeypatch.setenv(SETTING, text)
    assert questions_at_once() == number


def test_nobody_is_left_behind_and_nobody_starts_after_a_stop() -> None:
    """One job meets the limit: those on their way finish, the rest is not begun."""
    began: list[int] = []
    finished: list[int] = []
    together = threading.Barrier(4)

    def job(number: int):
        def work() -> None:
            began.append(number)
            together.wait(WAIT_S)
            if number == 0:
                raise PipelineFailure(FailureType.BUDGET_BLOCKED, "the limit is reached")
            time.sleep(0.2)
            finished.append(number)

        return work

    ahead = Ahead(4)
    ahead.fetch([job(n) for n in range(12)], 4)
    assert sorted(began) == [0, 1, 2, 3] and sorted(finished) == [1, 2, 3]
    assert ahead.on  # a limit is no trouble of the service: the step itself decides


def test_a_stop_by_the_user_sends_nothing_new() -> None:
    """Ctrl+C reaches the main thread while it waits. Those on their way finish."""
    began: list[int] = []
    finished: list[int] = []

    def job(number: int) -> None:
        began.append(number)
        if number == 3:  # one stop only: after a second one nobody is waited for
            _thread.interrupt_main()
        time.sleep(0.6)
        finished.append(number)

    with pytest.raises(KeyboardInterrupt):
        Ahead(4).fetch([partial(job, n) for n in range(24)], 4)
    assert len(began) == 4 and sorted(began) == sorted(finished)


@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError("no more threads")])
def test_a_stop_while_the_threads_start_begins_nothing(monkeypatch, error) -> None:
    submit = ahead_module.ThreadPoolExecutor.submit
    started: list[int] = []

    def stopped_at_the_third(pool, *work):
        future = submit(pool, *work)
        started.append(1)
        if len(started) == 3:
            raise error
        return future

    monkeypatch.setattr(ahead_module.ThreadPoolExecutor, "submit", stopped_at_the_third)
    began: list[int] = []
    with pytest.raises(KeyboardInterrupt) if error is KeyboardInterrupt else nullcontext():
        Ahead(4).fetch([partial(began.append, n) for n in range(24)], 4)
    time.sleep(0.3)
    assert began == []


def test_without_the_spend_record_nothing_is_asked_ahead(desk, monkeypatch) -> None:  # noqa: F811
    assert picture_questions.affordable(JOB) > 4
    monkeypatch.setattr(shared, "SPEND_DB_PATH", shared.path().with_name("gone.db"))
    assert picture_questions.affordable(JOB) == 0


@pytest.mark.parametrize(("error", "tries"), [(BusyError("slow down"), 1), (ValueError("x"), 3)])
def test_trouble_switches_it_off_for_the_rest_of_the_step(error: Exception, tries: int) -> None:
    def broken() -> None:
        raise error

    ahead = Ahead(2)
    for _ in range(5):
        ahead.fetch([broken, broken], 1)
    assert not ahead.on and ahead._failures >= tries


def test_a_thread_knows_its_step() -> None:
    name = contextvars.ContextVar("name", default="")
    name.set("stock")
    seen: list[str] = []
    Ahead(4).fetch([lambda: seen.append(name.get())] * 8, 4)
    assert seen == ["stock"] * 8


@pytest.mark.parametrize("limit", ["pictures", "run", "day", "test videos"])
@pytest.mark.parametrize("cents", [1, 2, 3, 5])
def test_near_a_limit_four_at_once_get_the_same_answers(
    desk,  # noqa: F811
    monkeypatch,
    cents: int,
    limit: str,
) -> None:
    """An open question holds a whole cent and costs a quarter. So only as many are asked ahead
    as fit at a whole cent each; the others are asked alone, as always."""
    if limit == "pictures":
        monkeypatch.setattr(picture_questions, "MOST_FOR_A_VIDEO", cents)
        monkeypatch.setattr(picture_questions, "KEPT_FOR_THE_LAST_LOOK", 0)
    elif limit == "day":
        day = LedgerService.for_job(JOB)._owner_daily_limits()[0]
        shared.reserve(
            entry_key="another video", job_id="other", provider_id="x",
            amount_minor=day - cents, daily_cap_minor=day,
        )  # fmt: skip
    elif limit == "test videos":
        shared.approve_test_budget(amount_minor=cents, by="Test Person")
        shared.register_test_run(JOB)
    else:
        approval = Path(os.environ["VP_RUN_APPROVALS_DIR"]) / f"{JOB}.json"
        text = approval.read_text(encoding="utf-8")
        approval.write_text(text.replace("1000", str(cents)), encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        time.sleep(0.02)
        return _reply("yes", usage={"cost": 0.0025})

    desk.ctx.extra["http_transport"] = httpx.MockTransport(handler)
    ahead, ready = Ahead(4), {}

    def ask(number: int) -> None:
        ready[number] = desk.ask(f"question {number}")[1]
        assert ready[number]  # never refused only because others are open

    ahead.fetch([partial(ask, n) for n in range(24)][: picture_questions.affordable(JOB)], 4)
    assert ahead._failures == 0 and len(ready) == (cents if cents > 1 else 0)
    assert not shared.kill_switch_enabled()  # it would stop every session
    answered = 0
    for number in range(24):
        try:
            answered += bool(ready.get(number) or desk.ask(f"question {number}")[1])
        except PipelineFailure as exc:
            assert limit != "pictures" and exc.failure_type is FailureType.BUDGET_BLOCKED
            break
    each = 0.25 * OPENROUTER_CREDIT_FEE
    alone = next((n for n in range(24) if math.ceil(n * each - 1e-9) + 1 > cents), 24)
    assert answered == alone


def test_the_same_film_with_about_none(monkeypatch) -> None:
    """Without a topic there is nothing about the subject, with four at once as with one."""
    films = []
    for at_once in (1, 4):
        film = Watched(monkeypatch, 5, at_once)
        films.append([clip.provider_clip_id for clip in film.make(about=None)])
    assert films[0] == films[1] and ABOUT["topic"]


def _full_minute(monkeypatch: pytest.MonkeyPatch, most: int) -> dict[str, float]:
    """The search limit with `most` places and a clock that only moves while somebody waits."""
    clock, lock = {"now": 1000.0}, threading.Lock()

    def sleep(seconds: float) -> None:
        with lock:
            clock["now"] += seconds

    monkeypatch.setattr(pixabay, "_REQUEST_TIMESTAMPS", [])
    monkeypatch.setattr(pixabay, "_MAX_REQUESTS_PER_MINUTE", most)
    monkeypatch.setattr(
        pixabay, "time", SimpleNamespace(monotonic=lambda: clock["now"], sleep=sleep)
    )
    return clock


def test_a_search_waits_on_when_another_thread_takes_the_last_place(monkeypatch) -> None:
    clock = _full_minute(monkeypatch, 1)
    take, first = pixabay._check_rate_limit, [True]

    def another_was_faster() -> None:
        if first.pop() if first else False:
            take()
        take()

    monkeypatch.setattr(pixabay, "_check_rate_limit", another_was_faster)
    pixabay._wait_for_rate_limit()
    assert clock["now"] > 1060.0


def test_many_threads_share_the_searches_of_a_minute_and_none_is_refused(monkeypatch) -> None:
    clock = _full_minute(monkeypatch, 3)
    failed: list[BaseException] = []

    def search() -> None:
        try:
            pixabay._wait_for_rate_limit()
        except BaseException as exc:
            failed.append(exc)

    threads = [threading.Thread(target=search) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not failed and not any(thread.is_alive() for thread in threads)
    assert clock["now"] > 1180.0  # twelve searches, three a minute: never more
