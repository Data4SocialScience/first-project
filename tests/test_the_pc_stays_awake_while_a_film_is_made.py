from __future__ import annotations

import ctypes
import sys

import pytest

from vp.media.ffmpeg import awake


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows is asked")
def test_windows_is_asked_to_stay_awake_and_released_again() -> None:
    def wish() -> int:
        """What this thread asks of Windows now (asking for nothing returns it)."""
        ask = ctypes.windll.kernel32.SetThreadExecutionState
        ask.restype = ctypes.c_uint32
        now = int(ask(ctypes.c_uint32(0x80000000)))
        ask(ctypes.c_uint32(now))
        return now

    # Whoever runs the tests may already ask for it; start from nothing.
    ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(0x80000000))
    with awake():
        assert wish() & 1
        with awake():  # one step inside another
            pass
        assert wish() & 1
    assert not wish() & 1
    with pytest.raises(ValueError, match="broken"), awake():
        raise ValueError("broken")
    assert not wish() & 1
