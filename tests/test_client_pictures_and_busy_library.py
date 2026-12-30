"""The client's own pictures in a film that shows its subject, and a picture server that is busy.

Every answer of the model and of the library is fake.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_film_shows_its_subject import ABOUT, Film, _numbers, _word
from test_picture_direction import _scene
from vp.contracts.capabilities import StockSearchRequest
from vp.providers import pixabay


class WithClient(Film):
    """The client gave one picture for each of these shots, named after its sentence."""

    client: tuple[int, ...] = ()

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        if "owner-supplied" not in prompt:
            return super().answer(prompt, images)
        fits = [n for n in self.client if f"Sentence {_word(n)}." in prompt]
        rows = [
            f'{{"id": "{name}", "score": {9 if fits and name == f"{fits[0]}.png" else 1}, '
            '"obviously_else": false, "shot_size": "wide"}'
            for name in (f"{n}.png" for n in self.client)
        ]
        return 200, '{"reviews": [' + ", ".join(rows) + "]}"

    def with_pictures(self, folder: Path) -> list:
        for n in self.client:
            (folder / f"{n}.png").write_bytes(f"video-{n}".encode())
        scenes = [_scene(n, f"Sentence {_word(n)}.", "thing") for n in _numbers(self.shots)]
        found = pixabay.PixabayStock(self.ctx).execute(
            StockSearchRequest(
                tenant_id="tenant_default", job_id="picture_direction", queries=("x",),
                scenes=scenes, aspect_ratio="16:9", owner_media_dir=str(folder),
                params={"video_about": ABOUT},
            )
        )  # fmt: skip
        self.metrics = {m.code: m for m in found.get("metrics") or ()}
        return found["candidates"]


@pytest.mark.parametrize("client", [(1,), (2, 3), (1, 4, 6)])
def test_the_clients_pictures_stay_and_the_others_show_the_subject(
    monkeypatch, tmp_path: Path, client: tuple[int, ...]
) -> None:
    film = WithClient(monkeypatch, 6)
    film.client = client
    monkeypatch.setattr(pixabay, "_owner_media_thumbnail", lambda path: path.read_bytes())
    clips = film.with_pictures(tmp_path)

    given = {n for n, clip in enumerate(clips, 1) if clip.provider == "owner"}
    assert given == set(client)
    assert [clips[n - 1].provider_clip_id for n in client] == [f"{n}.png" for n in client]
    # Nothing looks for something better than what the client gave.
    checked = {row["scene_id"] for row in film.ctx.extra["stock_picture_checks"]}
    assert checked == {f"scene_{n}" for n in _numbers(6) if n not in client}
    shown = film.metrics["subject_shown"]
    assert shown.detail["of"] == 6 - len(client) and shown.detail["gaps"] == []
    assert not {f"scene_{n}" for n in client} & set(shown.detail["shots"])
    assert shown.value > 0


def _busy(film: Film, monkeypatch, refusals: dict[str, int]) -> tuple[Counter, list[float]]:
    """The picture server refuses the first requests for a file; the part of its name counts."""
    asked: Counter = Counter()
    left = dict(refusals)
    paused: list[float] = []

    def request(client, method, url, **kwargs):
        asked[url] += 1
        for name, times in left.items():
            if name in url and times:
                left[name] -= 1
                return SimpleNamespace(status=429, body=b"slow down")
        return SimpleNamespace(status=200, body=url.encode())

    monkeypatch.setattr(pixabay.ProviderHTTPClient, "request", request)
    monkeypatch.setattr(pixabay.time, "sleep", paused.append)
    return asked, paused


@pytest.mark.parametrize("file", ["thumb-10.jpg", "video-10.mp4"])
def test_a_refused_file_is_asked_for_again_after_a_pause(monkeypatch, file: str) -> None:
    film = Film(monkeypatch, 1)
    review = film.judged
    film.judged = lambda shot, clip: review(shot, clip) | {"score": 10 if clip == "10" else 7}
    asked, paused = _busy(film, monkeypatch, {file: 2})
    (clip,) = film.make(about=None)
    assert clip.provider_clip_id == "10"  # the best one is not lost
    assert max(times for url, times in asked.items() if file in url) == 3
    assert paused == [5.0, 15.0]


def test_a_server_that_refuses_everything_costs_one_minute(monkeypatch) -> None:
    film = Film(monkeypatch, 3)
    asked, paused = _busy(film, monkeypatch, {"cdn.pixabay.com": 10_000})
    with pytest.raises(pixabay.PipelineFailure, match="no picture that fits"):
        film.make(about=None)
    assert paused == list(pixabay._BUSY_WAITS_S)
    assert max(asked.values()) <= 1 + len(paused)
