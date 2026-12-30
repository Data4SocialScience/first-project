"""Fetch several things of the picture step at once, before the step needs them.

Nothing is decided here. The threads only load searches and previews and ask questions ahead;
then the step goes through its work in the same order as with one at a time, and finds them
ready. What could not be fetched is missing, and the step does it itself, as patiently and as
strictly as always. So a busy service or a weak PC makes a video slower and never stops it.
"""

from __future__ import annotations

import contextvars
import os
import threading
from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.observability import get_logger

SETTING = "VP_PICTURES_AT_ONCE"
QUESTIONS_AT_ONCE = 4
_MOST_QUESTIONS = 8
_MOST_FAILURES = 3
_LOOK_UP_S = 0.2

_logger = get_logger("vp.visuals.ahead")


class BusyError(Exception):
    """The other side asks us to slow down."""


def questions_at_once() -> int:
    """The setting. 1 is one at a time, and so is anything that cannot be read."""
    raw = os.environ.get(SETTING, "").strip()
    if not raw:
        return QUESTIONS_AT_ONCE
    return min(_MOST_QUESTIONS, max(1, int(raw))) if raw.isdecimal() else 1


class Ahead:
    """One for each picture step. After trouble it stays off until the step is over."""

    def __init__(self, questions: int) -> None:
        self.questions = questions
        self.files = questions + questions // 2  # smaller, and they cost nothing
        self.answers: dict[str, str] = {}  # what was asked ahead, by the key of the question
        self._failures = 0

    @property
    def on(self) -> bool:
        return self.questions > 1 and self._failures < _MOST_FAILURES

    def fetch(self, jobs: Iterable[Callable[[], Any]], at_once: int) -> None:
        """Do these jobs, and come back only when every started one is finished and booked."""
        waiting = deque(jobs)
        if not self.on or len(waiting) < 2:
            return
        stopped = False
        all_there = threading.Event()  # a stop while they start would leave one unwatched

        def work() -> None:
            nonlocal stopped
            all_there.wait()
            while self.on and not stopped:
                try:
                    job = waiting.popleft()
                except IndexError:
                    return
                try:
                    job()
                except BusyError as exc:
                    self._failures = _MOST_FAILURES
                    _logger.warning("pictures.one_at_a_time", reason=str(exc))
                except PipelineFailure as exc:
                    # Our own limits and refusals hold for the next ones as well. The step
                    # meets them itself and decides what they mean.
                    if exc.failure_type in (FailureType.UNKNOWN_OUTCOME, FailureType.RETRYABLE):
                        self._failures += 1
                    else:
                        stopped = True
                    _logger.warning("pictures.not_fetched_ahead", reason=exc.message)
                except Exception as exc:
                    self._failures += 1
                    _logger.warning("pictures.not_fetched_ahead", reason=repr(exc))

        try:
            with ThreadPoolExecutor(min(at_once, len(waiting))) as pool:
                try:
                    # A thread begins without the name of the step, which every cost needs.
                    threads = [
                        pool.submit(contextvars.copy_context().run, work)
                        for _ in range(min(at_once, len(waiting)))
                    ]
                    all_there.set()
                    while wait(threads, timeout=_LOOK_UP_S).not_done:
                        pass  # in short steps, or Windows hears Ctrl+C only at the very end
                except BaseException:  # the user stops the run: only those on their way finish
                    stopped = True
                    all_there.set()
                    raise
        except RuntimeError as exc:  # the PC gives us no more threads
            self._failures = _MOST_FAILURES
            _logger.warning("pictures.one_at_a_time", reason=str(exc))
