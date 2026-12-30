"""The editor names things that a camera films, and the library is asked whether it has them.

The counts are the real ones of 30 December 2026: of 40 clips that Pixabay answered, so many
carried every word of the search. Every model answer here is fake.
"""

from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from test_film_shows_its_subject import ABOUT, Film, _hits, _no_gap, _numbers, _seen, _word
from test_picture_direction import _review
from vp.providers import pixabay
from vp.visuals import direct, judge, subject
from vp.visuals.ahead import SETTING
from vp.visuals.direct import Direction, Idea
from vp.visuals.judge import Item, Line, Picture
from vp.visuals.subject import Subject, things_in_stock

REAL_COUNTS = {
    "ai computer": 1, "ai healthcare": 0, "ai education": 0, "ai finance": 0, "ai assistant": 0,
    "machine learning": 0, "robot": 18, "robotic arm": 3, "server room": 5, "programming code": 16,
    "smartphone app": 28, "software developer": 29, "honeycomb": 34, "beehive": 40,
    "honey bee": 35, "beekeeper": 8, "honey": 33, "bee flower": 39,
}  # fmt: skip


def _about(*searches: str) -> Subject:
    return Subject(searches=searches, names=tuple(f"a {search}" for search in searches))


def _stock(search: str) -> int:
    return REAL_COUNTS[search]


def test_words_that_only_name_the_subject_are_thrown_out_by_the_library() -> None:
    """The editor's six searches in the paid trial. Not one of them had clips."""
    asked: list[list[str]] = []

    def others(missing) -> Subject:
        asked.append(list(missing))
        return _about("robot", "robotic arm", "server room", "ai computer")

    first = _about("ai computer", "ai healthcare", "ai education", "ai finance", "machine learning")
    found = things_in_stock(first, _stock, others)
    assert found.searches == ("robot", "robotic arm", "server room")
    assert found.names == ("a robot", "a robotic arm", "a server room")
    assert asked == [list(first.searches)]


def test_things_that_the_library_has_cost_no_question_more() -> None:
    bees = _about("honeycomb", "beehive", "honey bee", "beekeeper", "honey", "bee flower")
    assert things_in_stock(bees, _stock, lambda missing: pytest.fail("not needed")) == bees


def test_nothing_in_stock_keeps_the_editor_s_words() -> None:
    about = _about("ai finance", "ai education")
    assert things_in_stock(about, _stock, lambda missing: Subject()) == about


def _things(*searches: str) -> dict:
    return {"things": [{"name": f"a {s} at work", "search": s} for s in searches],
            "symbols": ["bee icon"]}  # fmt: skip


class ThingFilm(Film):
    """The editor answers with numbered things; `points` says which one a shot shows."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, shots: int) -> None:
        super().__init__(monkeypatch, shots)
        self.block = _things("beehive", "honey bee", "honeycomb", "beekeeper", "bee garden")
        self.library["bee garden"] = _hits(580, "bee garden", 12)
        self.points: dict[int, object] = {}
        self.others: object = {}

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        if "The library has no clips for these searches" in prompt:
            self.calls.append(("others", prompt))
            return 200, json.dumps(self.others)
        status, text = super().answer(prompt, images)
        if self.calls and self.calls[-1][0] == "direct" and "world" in text:
            reply = json.loads(text)
            for number, row in enumerate(reply["shots"], 1):
                row["thing"] = self.points.get(number, 0)
            text = json.dumps(reply)
        return status, text


def test_a_shot_with_a_number_searches_that_very_thing(monkeypatch) -> None:
    film = ThingFilm(monkeypatch, 6)
    film.points = {1: 2, 4: 3}
    clips = film.make()
    ideas = film.metrics["picture_direction"].detail["ideas"]
    assert ideas["scene_1"]["searches"] == ("honey bee", "own b")
    assert [n for n in _numbers(6) if ideas[f"scene_{n}"]["shows_subject"]] == [1, 4]
    assert _no_gap(clips) and film.named("others") == 0


@pytest.mark.parametrize("number", [True, "2", 0, -1, 9, 2.0, None])
def test_only_a_number_of_the_list_counts(monkeypatch, number: object) -> None:
    film = ThingFilm(monkeypatch, 3)
    film.points, film.marked = {1: number}, {1}  # and a bare "it shows the subject" is no proof
    film.make()
    ideas = film.metrics["picture_direction"].detail["ideas"]
    assert not ideas["scene_1"]["shows_subject"]


def test_a_thing_without_clips_is_replaced_before_the_shots_are_searched(monkeypatch) -> None:
    film = ThingFilm(monkeypatch, 6)
    film.block = _things("bee office", "bee economy", "beehive")
    film.library["bee office"] = _hits(900, "christmas tree", 40)  # strangers, as Pixabay sends
    film.points = {1: 1, 2: 3}
    film.others = _things("honeycomb", "beekeeper", "bee economy")
    clips = film.make()
    assert film.named("others") == 1
    direction = film.metrics["picture_direction"].detail
    assert direction["subject"]["searches"] == ("beehive", "honeycomb", "beekeeper")
    assert direction["ideas"]["scene_1"]["searches"] == ("own b",)
    assert not direction["ideas"]["scene_1"]["shows_subject"]
    assert direction["ideas"]["scene_2"]["shows_subject"]
    assert _no_gap(clips)
    assert not [c for c in clips if int(c.provider_clip_id) >= 900]


@pytest.mark.parametrize("reply", [None, [], "honey", {"things": "beehive"}, {"things": [3, {}]}])
def test_a_useless_second_answer_stops_nothing(monkeypatch, reply: object) -> None:
    film = ThingFilm(monkeypatch, 4)
    film.block, film.others = _things("bee office", "beehive"), reply
    assert _no_gap(film.make())


def test_comparison_and_check_ask_for_the_same_things(monkeypatch) -> None:
    film = ThingFilm(monkeypatch, 4)
    film.make()
    for kind in ("compare", "judge"):
        (prompt, *_) = [prompt for name, prompt in film.calls if name == kind]
        assert "a beehive at work; a honey bee at work" in prompt and "point" in prompt


def test_the_last_look_knows_the_things(monkeypatch) -> None:
    about = Direction("w", {"a": Idea("x", "", ("y",))}, (), _about("beehive"))
    assert direct.from_data(json.loads(json.dumps(direct.as_data(about)))) == about


def test_no_word_about_one_topic_in_the_program() -> None:
    text = subject.for_the_editor("T") + subject.for_other_things("T", ["x"])
    for word in ("robot", "artificial", " AI ", "server", "bee", "honey", "price"):
        assert word not in text


# --- fewer searches ---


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
            film = ThingFilm(patch, 9)
            for n in _numbers(9):  # rich searches: the photos of the other ideas are skipped
                film.library[f"own {_word(n)}"] = _hits(n * 30, f"own {_word(n)}", 24)
            film.own = film.scores = {2: 5, 6: 5}  # these two look for photos as well
            film.points = {1: 2, 4: 3}
            _with_regions(film, region)
            made = film.make(about=ABOUT | {"audience": "Pakistan"})
            assert any(name.startswith("south asia") for name in film.searched)
            clips = [(c.scene_id, c.provider_clip_id, c.grade) for c in made]
            found[at_once] = (clips, Counter(film.searched), Counter(film.calls))
    assert found["1"] == found["4"]


# --- the same place twice, drawings, weak pictures ---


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


def test_no_two_shots_show_the_same_place(monkeypatch) -> None:
    film = Film(monkeypatch, 2)
    for name in ("own b", "own c"):
        for hit in film.library[name]:
            hit |= {"user_id": 7, "tags": f"{name}, office, desk, woman".replace(" ", ", ")}
    film.library["own c"][5]["user_id"] = 9
    film.library["own c"][5]["id"] = 25
    clips = film.make(about=None)
    assert clips[1].provider_clip_id == "25"


def test_a_drawing_is_only_taken_when_nothing_filmed_fits(monkeypatch) -> None:
    film = Film(monkeypatch, 1)
    film.review = lambda clip: _review(clip, 8 if clip == "17" else 9, drawn=clip != "17")
    film.judged = lambda shot, clip: film.review(clip)  # the same answer in every question
    (clip,) = film.make()
    assert clip.provider_clip_id == "17"


def test_drawings_are_at_most_one_shot_in_six(monkeypatch) -> None:
    film = Film(monkeypatch, 12)
    judged = film.judged
    film.judged = lambda shot, clip: judged(shot, clip) | {"drawn": int(clip) % 10 < 7}
    clips = film.make()
    drawn = [c for c in clips if int(c.provider_clip_id) < 500 and int(c.provider_clip_id) % 10 < 7]
    assert len(drawn) <= subject.symbols_allowed(12)


# --- names on things in use ---


def _questions() -> list[str]:
    item = Item("a", Picture("a", (b"x",)), Line("words"))
    scene = {"scene_id": "a", "line": Line("words"), "world": "w", "see": "s", "wrong": ""}
    asked: list[str] = []
    direct.compare_together([(scene, {"1": b"x"})], lambda text, *_: asked.append(text) or "")
    return [
        direct._flat(judge.judge_request([item], {}))[0], *asked, direct.compare_prompt(scene, ["1"])
    ]  # fmt: skip


@pytest.mark.parametrize("setting", [None, "", "no", "1", "true"])
def test_names_stay_a_fault_until_the_owner_decides(monkeypatch, setting: str | None) -> None:
    monkeypatch.delenv(judge.NAMES_SETTING, raising=False)
    before = _questions()
    if setting is not None:
        monkeypatch.setenv(judge.NAMES_SETTING, setting)
    assert _questions() == before
    assert not any("One exception" in question for question in before)


def test_the_owner_can_allow_names_on_things_in_use(monkeypatch) -> None:
    monkeypatch.setenv(judge.NAMES_SETTING, "ok")
    for question in _questions():
        assert question.count("One exception") == 1 and "Advertising" in question


def test_with_the_subject_seen_films_need_no_symbol(monkeypatch) -> None:
    film = ThingFilm(monkeypatch, 18)
    film.points = {n: 1 + n % 5 for n in range(1, 19, 2)}
    clips = film.make()
    assert sum(_seen(clips)) >= 8 and not film.metrics["subject_shown"].detail["symbols"]


@pytest.mark.parametrize(
    ("film", "pairs"),
    [
        ("x..x..x..x..x..x..", ["2 3", "5 6", "8 9", "11 12"]),  # 6 of 18, 8 wanted
        ("x.x.x.x.x.x.x.x...", []),  # 8 of 18 are enough
        ("x..x..x.x.x.x.x..x", []),
        ("...x..", ["5 6"]),  # the first two are a gap already
        ("x..?x....", ["2 3"]),
        ("x", []),
        ("", []),
    ],
)
def test_more_places_only_when_too_few_shots_show_the_subject(film: str, pairs: list) -> None:
    kind = {"x": True, ".": False, "?": None}
    found = subject.more_places([(str(n), kind[sign]) for n, sign in enumerate(film, 1)])
    assert [" ".join(pair) for pair in found] == pairs


def test_too_few_shots_with_the_subject_get_more_where_the_words_allow_it(monkeypatch) -> None:
    film = ThingFilm(monkeypatch, 18)
    film.points = {n: 1 + n % 5 for n in range(1, 19, 3)}  # no gap, but only 6 of 18
    clips = film.make()
    assert sum(_seen(clips)) >= 8 and not film.metrics["subject_shown"].detail["symbols"]
