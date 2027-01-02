"""Three rules for every topic: no empty clip, a nearly black one or a second clip of one
filming only as a last resort, and no search that the library has already answered.

Every model answer here is fake.
"""

from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np
import pytest

from test_film_shows_its_subject import ABOUT, Film, _hits, _no_gap, _numbers, _word
from test_picture_direction import Studio, _hit, _idea, _review, _scene
from vp.providers import pixabay
from vp.visuals import direct, subject
from vp.visuals.ahead import SETTING
from vp.visuals.frames import nearly_black, same_picture, shows_nothing
from vp.visuals.subject import Subject

# --- the library is counted ---


def test_searches_that_the_library_has_not_are_left_out() -> None:
    """The counts are real, of 30 December 2026: `ai finance` brought 40 strangers."""
    counts = {"ai computer": 1, "ai finance": 0, "robot": 18, "robotic arm": 3}
    about = Subject("machines", tuple(counts), ("ai icon",))
    found = subject.in_stock(about, counts.__getitem__)
    assert found == Subject("machines", ("robot", "robotic arm"), ("ai icon",))


def test_nothing_in_stock_keeps_the_editor_s_searches() -> None:
    about = Subject("", ("ai finance", "ai education"))
    assert subject.in_stock(about, lambda search: 0) == about


def test_strangers_are_never_searched_for_as_the_subject(monkeypatch) -> None:
    film = Film(monkeypatch, 6)
    first, *rest = film.block["searches"]
    film.library[first] = _hits(900, "christmas tree", 40)  # strangers, as Pixabay sends them
    clips = film.make()
    assert first not in film.metrics["picture_direction"].detail["subject"]["searches"]
    assert rest and not [c for c in clips if int(c.provider_clip_id) >= 900]


# --- fewer searches ---


def test_clips_counted_before_fill_the_gaps_when_the_library_goes_down(monkeypatch) -> None:
    film = Film(monkeypatch, 3)
    ask = pixabay.ProviderHTTPClient.request_json

    def down(client, method, url, **kwargs):
        if film.named("judge"):
            raise pixabay.PipelineFailure(pixabay.FailureType.RETRYABLE, "the library is down")
        return ask(client, method, url, **kwargs)

    monkeypatch.setattr(pixabay.ProviderHTTPClient, "request_json", down)
    assert _no_gap(film.make())


def _region_film(monkeypatch, shots: int, tags: str) -> tuple[Film, list[str]]:
    film = Film(monkeypatch, shots)
    _with_regions(film, tags)
    film.make(about=ABOUT | {"audience": "Pakistan"})
    return film, [name for name in film.searched if name.startswith("south asia")]


def _with_regions(film: Film, tags: str) -> None:
    """The editor names a search for the viewers' region in every shot."""
    ask = film.answer

    def answer(prompt, images):
        status, text = ask(prompt, images)
        if film.calls and film.calls[-1][0] == "direct":
            reply = json.loads(text)
            for number, row in enumerate(reply["shots"], 1):
                row["local"] = f"south asia {_word(number)}{_word(number)}"
                film.library[row["local"]] = _hits(3000 + number * 40, tags or "stranger", 3)
                if tags:
                    for hit in film.library[row["local"]]:
                        hit["tags"] = row["local"].replace(" ", ", ")
            text = json.dumps(reply)
        return status, text

    film.answer = answer


@pytest.mark.parametrize("at_once", ["1", "4"])
def test_a_region_that_the_library_does_not_have_is_not_searched_for_every_shot(
    monkeypatch, at_once: str
) -> None:
    """In the trial 35 of 147 searches were for the region, and not one brought a clip."""
    monkeypatch.setenv(SETTING, at_once)
    _, asked = _region_film(monkeypatch, 12, "")
    assert len(asked) == pixabay._REGION_TRIES == 3


def test_a_region_that_the_library_has_is_searched_for_every_shot(monkeypatch) -> None:
    _, asked = _region_film(monkeypatch, 8, "here")
    assert len(set(asked)) == 8


@pytest.mark.parametrize(("hits", "photo_searches"), [(24, 1), (8, 3)])
def test_clips_of_all_ideas_compete_but_photos_stop_at_a_rich_search(
    monkeypatch, hits: int, photo_searches: int
) -> None:
    film = Film(monkeypatch, 1)
    names = ("alpha", "beta", "gamma")
    asked: list[tuple[str, str]] = []

    def library(client, method, url, **kwargs):
        query = parse_qs(urlsplit(url).query)
        name, page = query["q"][0], int(query["page"][0])
        kind = "video" if "/videos/" in url else "photo"
        if page == 1:
            asked.append((kind, name))
        first = 1000 * page + (5000 if kind == "photo" else 0) + 50 * names.index(name)
        return {"hits": _hits(first, name, hits)}, SimpleNamespace(provider_request_id="stub")

    monkeypatch.setattr(pixabay.ProviderHTTPClient, "request_json", library)
    ask = film.answer

    def answer(prompt, images):
        status, text = ask(prompt, images)
        if film.calls and film.calls[-1][0] == "direct":
            reply = json.loads(text)
            reply["shots"][0]["searches"] = list(names)
            text = json.dumps(reply)
        return status, text

    film.answer = answer
    film.review = lambda clip: _review(clip, 5)  # nothing fits: photos are looked for too
    film.make(about=None)
    assert {name for kind, name in asked if kind == "video"} == set(names)
    assert len({name for kind, name in asked if kind == "photo"}) == photo_searches


@pytest.mark.parametrize("region", ["", "here"])
def test_four_at_once_search_and_ask_exactly_what_one_at_a_time_does(monkeypatch, region) -> None:
    """Asked ahead in other words, a question would be paid twice; a skipped search would cost."""
    found = {}
    for at_once in ("1", "4"):
        with monkeypatch.context() as patch:
            patch.setenv(SETTING, at_once)
            film = Film(patch, 9)
            for n in _numbers(9):  # rich searches: the photos of the other ideas are skipped
                film.library[f"own {_word(n)}"] = _hits(n * 30, f"own {_word(n)}", 24)
            film.own = film.scores = {2: 5, 6: 5}  # these two look for photos as well
            film.marked = {1, 4}
            _with_regions(film, region)
            made = film.make(about=ABOUT | {"audience": "Pakistan"})
            assert any(name.startswith("south asia") for name in film.searched)
            clips = [(c.scene_id, c.provider_clip_id, c.grade) for c in made]
            found[at_once] = (clips, Counter(film.searched), Counter(film.calls))
    assert found["1"] == found["4"]


# --- the same place twice ---


def _clip(number: int, user: int = 7, tags: str = "office, desk, woman, laptop") -> dict:
    return {"id": number, "user_id": user, "tags": tags}


@pytest.mark.parametrize(
    ("other", "same"),
    [
        (_clip(27091), True),
        (_clip(27091, user=8), False),
        (_clip(27191), False),
        (_clip(27091, tags="beach, sea, sunset"), False),
        ({"id": 27091, "tags": "office, desk, woman, laptop"}, False),
        ({"id": "cov-x", "user_id": 7, "tags": "office"}, False),
    ],
)
def test_two_clips_of_one_filming(other: dict, same: bool) -> None:
    assert pixabay.same_filming(_clip(27092), other) is same


def test_two_real_clips_of_one_office() -> None:
    """Side by side in the paid trial of 30 December 2026: 12 of 28 tags in common."""
    one = "office, work, business, laptop, professional, company, coworkers, team, technology, "
    one += "workspace, meeting, collaboration, indoor, people, desk, computer, productivity, "
    one += "employees, working, furniture"
    other = "office, woman, computer, work, business, laptop, professional, female, company, "
    other += "project, workspace, colleagues, document, typing, desk, window, daytime, technology, "
    other += "indoor, meeting"
    assert pixabay.same_filming(_clip(27091, tags=one), _clip(27092, tags=other))


@pytest.mark.parametrize(("another", "second"), [(8, "25"), (4, "20")])
def test_the_same_place_twice_only_when_nothing_else_fits(
    monkeypatch, another: int, second: str
) -> None:
    """A film must not stop, or take a weak clip, because its one good place comes again."""
    film = Film(monkeypatch, 2)
    film.review = lambda clip: _review(clip, another if clip == "25" else 8)
    film.judged = lambda shot, clip: film.review(clip)
    for name in ("own b", "own c"):
        for hit in film.library[name]:
            hit |= {"user_id": 7, "tags": f"{name}, office, desk, woman".replace(" ", ", ")}
    film.library["own c"][5]["user_id"] = 9
    film.library["own c"][5]["id"] = 25
    clips = film.make(about=None)
    assert clips[1].provider_clip_id == second


@pytest.mark.parametrize(("wrong", "second"), [(set(), "12"), ({12}, "20")])
def test_a_place_seen_before_is_exchanged_as_soon_as_another_clip_fits(
    monkeypatch, wrong: set[int], second: str
) -> None:
    """Its own idea has only that place; the idea of the other shot with these words helps."""
    office = {"user_id": 7, "tags": "office, desk, woman"}
    library = {
        "office desk": [_hit(10, "") | office, _hit(12, "office, desk, man") | {"user_id": 9}],
        "office woman": [_hit(20, "") | office],
    }
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "w", "shots": [_idea(1, "office desk"), _idea(2, "office woman")]}
    studio.review = lambda clip: _review(clip, 8 if clip == "12" else 9)
    studio.wrong = wrong
    first, other = studio.run(_scene(1, "They work.", "work"), _scene(2, "They work.", "work"))
    assert [first.provider_clip_id, other.provider_clip_id] == ["10", second]
    assert first.grade == other.grade == "good"
    assert "rethink" not in [name for name, _ in studio.calls]  # no new question for it


@pytest.mark.parametrize(("fits", "second"), [(True, "30"), (False, "20")])
def test_a_place_seen_before_joins_the_question_for_new_ideas(
    monkeypatch, fits: bool, second: str
) -> None:
    """Asked for another shot anyway. Its own clip stays when the new idea brings nothing."""
    office = {"user_id": 7, "tags": "office, desk, woman"}
    library = {
        "office desk": [_hit(10, "") | office],
        "office woman": [_hit(20, "") | office],
        "dark path": [_hit(40, "dark, path")],
        "busy market": [_hit(30, "busy, market")],
        "sunny park": [_hit(50, "sunny, park")],
    }
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "w", "shots": [
        _idea(1, "office desk"), _idea(2, "office woman"), _idea(3, "dark path")]}  # fmt: skip
    studio.new_ideas = [_idea(2, "busy market"), _idea(3, "sunny park")]
    studio.wrong = {40} if fits else {40, 30}
    chosen = studio.run(
        _scene(1, "They work.", "work"),
        _scene(2, "They talk.", "talk"),
        _scene(3, "They walk.", "walk"),
    )
    assert [clip.provider_clip_id for clip in chosen] == ["10", second, "50"]
    assert [clip.grade for clip in chosen] == ["good"] * 3
    asked = [prompt for name, prompt in studio.calls if name == "rethink"]
    assert len(asked) == 1 and "another shot of this video shows the same place" in asked[0]


@pytest.mark.parametrize("at_once", ["1", "4"])
@pytest.mark.parametrize(("other_fits", "second"), [(True, "12"), (False, "20")])
def test_one_film_under_two_numbers_is_a_place_seen_before(
    monkeypatch, other_fits: bool, second: str, at_once: str
) -> None:
    """Two makers, other tags, one picture: only the picture tells. It is never forbidden."""
    monkeypatch.setenv(SETTING, at_once)
    library = {
        "office desk": [_hit(10, "office, desk") | {"user_id": 7}],
        "late work": [_hit(20, "late, work") | {"user_id": 8}, _hit(12, "late, work")],
    }
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "w", "shots": [_idea(1, "office desk"), _idea(2, "late work")]}
    studio.review = lambda clip: _review(clip, 9 if clip in ("10", "20") else 8)
    studio.wrong = set() if other_fits else {12}
    monkeypatch.setattr(
        pixabay,
        "same_picture",
        lambda one, other: all(b"10" in x or b"20" in x for x in (one, other)),
    )
    first, other = studio.run(_scene(1, "They work.", "work"), _scene(2, "They talk.", "talk"))
    assert [first.provider_clip_id, other.provider_clip_id] == ["10", second]
    assert first.grade == other.grade == "good"


# --- dark and empty clips ---


def _jpeg(picture: np.ndarray) -> bytes:
    return cv2.imencode(".jpg", picture.astype(np.uint8))[1].tobytes()


def _black(lamps: int = 0) -> np.ndarray:
    """A dark server room: `lamps` small lights in 432 x 768 pixels of black."""
    picture = np.full((432, 768), 6)
    for n in range(lamps):
        y, x = 20 + 37 * n % 400, 30 + 131 * n % 700
        picture[y : y + 8, x : x + 8] = 230
    return picture


def _night() -> np.ndarray:
    """A bright thing in the dark, as a drone or a bridge at night: 6 percent of the picture."""
    picture = _black()
    picture[160:270, 300:480] = 180
    return picture


@pytest.mark.parametrize(
    ("picture", "black", "nothing"),
    [
        (_black(), True, True),
        (_black(20), True, False),
        (np.full((432, 768), 86), False, True),
        (np.full((432, 768), 250), False, True),
        (_night(), False, False),
        (np.tile(np.arange(768) % 64 * 3, (432, 1)), False, False),
    ],
)
def test_dark_and_empty_pictures(picture: np.ndarray, black: bool, nothing: bool) -> None:
    assert nearly_black(_jpeg(picture)) is black
    assert shows_nothing(_jpeg(picture)) is nothing


@pytest.mark.parametrize("data", [b"", b"no picture", b"\xff\xd8\xff"])
def test_what_cannot_be_read_is_not_judged(data: bytes) -> None:
    assert not shows_nothing(data) and not nearly_black(data)
    assert not same_picture(data, data)


def test_the_same_picture_in_another_size_and_light() -> None:
    """Two makers upload one film: the size and the brightness differ, the picture does not."""
    room = cv2.resize(np.random.default_rng(3).uniform(20, 200, (9, 16)), (768, 432))
    copy = cv2.resize(room, (640, 360)) * 0.8 + 25
    other = cv2.resize(np.random.default_rng(4).uniform(20, 200, (9, 16)), (768, 432))
    assert same_picture(_jpeg(room), _jpeg(copy))
    assert not same_picture(_jpeg(room), _jpeg(other))
    plain = np.full((432, 768), 250)
    assert not same_picture(_jpeg(plain), _jpeg(plain))  # every plain picture is like the next


@pytest.mark.parametrize("at_once", ["1", "4"])
def test_an_empty_clip_is_neither_asked_about_nor_chosen(monkeypatch, at_once: str) -> None:
    monkeypatch.setenv(SETTING, at_once)
    film = Film(monkeypatch, 2)
    film.review = lambda clip: _review(clip, 10 if clip == "13" else 8)
    film.judged = lambda shot, clip: film.review(clip)
    monkeypatch.setattr(pixabay, "shows_nothing", lambda data: b"13" in data)
    clips = film.make()
    assert "13" not in [clip.provider_clip_id for clip in clips]
    assert not [prompt for name, prompt in film.calls if '"13"' in prompt]


@pytest.mark.parametrize("at_once", ["1", "4"])
@pytest.mark.parametrize(("others", "chosen"), [(7, "15"), (5, "13")])
def test_a_nearly_black_clip_only_gives_way_to_a_brighter_one_that_fits(
    monkeypatch, others: int, chosen: str, at_once: str
) -> None:
    """A film about stars keeps its night sky: there nothing brighter fits."""
    monkeypatch.setenv(SETTING, at_once)
    film = Film(monkeypatch, 1)
    scores = {"13": 9, "15": others}
    film.review = lambda clip: _review(clip, scores.get(clip, 5))
    film.judged = lambda shot, clip: film.review(clip)
    monkeypatch.setattr(pixabay, "nearly_black", lambda data: b"13" in data)
    (clip,) = film.make(about=None)
    assert (clip.provider_clip_id, clip.grade) == (chosen, "good")


def test_a_clip_that_is_empty_in_the_seconds_shown_is_exchanged(monkeypatch) -> None:
    """Its small preview can come from another second."""
    film = Film(monkeypatch, 2)
    (first, _) = film.make(about=None)
    empty = first.provider_clip_id
    film = Film(monkeypatch, 2)
    monkeypatch.setattr(
        "vp.visuals.settle.shows_nothing", lambda data: f"-{empty}".encode() in data
    )
    clips = film.make(about=None)
    assert empty not in [clip.provider_clip_id for clip in clips]
    assert all(clip.media_kind != "card" for clip in clips)


def test_the_comparison_calls_an_unclear_clip_a_fault() -> None:
    assert "cannot tell at a glance" in direct._COMPARE
