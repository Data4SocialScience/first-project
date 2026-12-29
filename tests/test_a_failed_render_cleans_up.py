"""A failed render shows its own error and leaves no large files behind."""

from __future__ import annotations

import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tests.test_editing_repairs import MemoryContext

from vp.adapters.builtins import render_adapters
from vp.contracts.capabilities import RenderRequest
from vp.domain.timeline import Timeline
from vp.media import renderer
from vp.media.ffmpeg import FFmpegError

windows_only = pytest.mark.skipif(
    sys.platform != "win32", reason="only Windows refuses to delete a file that is in use"
)


@pytest.fixture
def temp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """The temporary folder of the PC, with the running render of another job in it."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    other = tmp_path / "vp_render_other_job"
    other.mkdir()
    (other / "part.mp4").write_bytes(b"still needed")
    return tmp_path


def _left(temp: Path) -> list[str]:
    """What is left of the render, without the other job, which must be untouched."""
    assert (temp / "vp_render_other_job" / "part.mp4").read_bytes() == b"still needed"
    files = (p for p in temp.rglob("*") if p.is_file())
    return sorted(p.name for p in files if p.parent.name != "vp_render_other_job")


class _Render:
    """The real renderer; only the drawing and FFmpeg are replaced."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.error: Exception | None = None
        self.held: Any = None

        def draw(*_: Any, work: Path, **__: Any) -> list[Any]:
            # The first and the last name in the folder: one stuck file must not stop the rest.
            for name in ("a_clip.mp4", "z_clip.mp4"):
                (work / name).write_bytes(b"large" * 1000)
            profile = work / "text_1" / "profile"
            profile.mkdir(parents=True)
            self.held = (profile / "browser.lock").open("wb")
            return []

        def run(plan: Any, **_: Any) -> None:
            if self.error:
                raise self.error
            Path(plan.args[-1]).write_bytes(b"film")

        monkeypatch.setattr(render_adapters, "draw_text_layers", draw)
        monkeypatch.setattr(render_adapters, "execute_plan", run)
        monkeypatch.setattr(
            render_adapters,
            "probe_or_raise",
            lambda _: SimpleNamespace(width=1920, height=1080, duration_s=3.0),
        )

    def __call__(self) -> bytes:
        ctx = MemoryContext()
        timeline = Timeline(
            timeline_id="tl", job_id="j", tenant_id="t", width=1920, height=1080, duration_s=3.0
        )
        ref = ctx.write_artifact(timeline.model_dump_json().encode())
        made = render_adapters.FFmpegRenderer(ctx).execute(  # type: ignore[arg-type]
            RenderRequest(
                tenant_id="t", job_id="j", timeline_ref=ref, format="long_form", preset="master"
            )
        )
        return ctx.read_bytes(made["artifacts"][0].artifact_id)


@pytest.fixture
def render(monkeypatch: pytest.MonkeyPatch, temp: Path) -> Any:
    made = _Render(monkeypatch)
    yield made
    if made.held:
        made.held.close()


@windows_only
def test_an_open_browser_does_not_hide_the_error(
    render: _Render, temp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(render_adapters, "CLEAN_UP_S", 0.3, raising=False)
    render.error = FFmpegError("the real reason")
    with pytest.raises(FFmpegError, match="the real reason"):
        render()
    assert _left(temp) == ["browser.lock"]  # the clips are gone, only the held file is left


def test_nothing_is_left_once_the_browser_closes(render: _Render, temp: Path) -> None:
    render.error = FFmpegError("the real reason")
    closing = threading.Timer(0.5, lambda: render.held.close())
    closing.start()
    with pytest.raises(FFmpegError, match="the real reason"):
        render()
    closing.join()
    assert _left(temp) == []
    assert [p.name for p in temp.iterdir()] == ["vp_render_other_job"]


def test_a_finished_film_survives_an_open_browser_and_a_retry_works(
    render: _Render, temp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(render_adapters, "CLEAN_UP_S", 0.3, raising=False)
    render.error = FFmpegError("the real reason")
    with pytest.raises(FFmpegError):
        render()
    still_open = render.held
    render.error = None
    try:
        assert render() == b"film"
    finally:
        still_open.close()
    assert set(_left(temp)) <= {"browser.lock"}


def test_a_stuck_part_file_does_not_hide_the_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fails(*_: Any, **__: Any) -> str:
        raise FFmpegError("the real reason")

    def locked(*_: Any, **__: Any) -> None:
        raise PermissionError(13, "in use")

    monkeypatch.setattr(renderer, "run_ffmpeg", fails)
    monkeypatch.setattr(Path, "unlink", locked)
    plan: Any = SimpleNamespace(part_args=[["x"]], args=["y"], part_files=[tmp_path / "part.mkv"])
    with pytest.raises(FFmpegError, match="the real reason"):
        renderer.execute_plan(plan)
