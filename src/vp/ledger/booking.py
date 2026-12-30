"""One booking at a time, also when several calls are on their way at once.

The booking of a call (limits, reserve, record, price) reads and writes one database session,
which only one thread may use. So a thread holds `held` for all of it and lets go only while the
call itself is on its way. What a thread checks and then reserves in one `held` block cannot be
changed by another one in between: two calls never both take the last cent.

With one call at a time nothing here ever waits.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import wraps
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")

_lock = threading.RLock()
_mine = threading.local()  # how many `held` blocks this thread is in
_on_their_way: set[str] = set()


@contextmanager
def held() -> Iterator[None]:
    """Nobody else books or reads the record in this block, except during `on_its_way`."""
    with _lock:
        _mine.depth = getattr(_mine, "depth", 0) + 1
        try:
            yield
        finally:
            _mine.depth -= 1


def one_at_a_time[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    @wraps(function)
    def alone(*args: P.args, **kwargs: P.kwargs) -> R:
        with held():
            return function(*args, **kwargs)

    return alone


@contextmanager
def on_its_way(entry_id: str) -> Iterator[None]:
    """Let the others book while this call is sent. Its entry must be saved as sent before."""
    depth = getattr(_mine, "depth", 0)
    _on_their_way.add(entry_id)
    _mine.depth = 0
    for _ in range(depth):
        _lock.release()
    try:
        yield
    finally:
        for _ in range(depth):
            _lock.acquire()
        _mine.depth = depth
        _on_their_way.discard(entry_id)


def is_on_its_way(entry_id: str) -> bool:
    """Is a thread of this process still waiting for the answer of this call?

    After a crash the answer is no: then nobody will book the call any more.
    """
    return entry_id in _on_their_way
