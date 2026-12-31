"""Pictures for the mood and the words of the whole video. Every model answer here is fake."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockCandidate, StockSearchRequest, StockSearchResult
from vp.providers import openverse, pixabay
from vp.visuals import direct
from vp.visuals.judge import Line

GLOOMY, BRIGHT, MUG, POUR = 1, 2, 3, 4


class Context:
    tenant_id = "tenant_default"
    job_id = "picture_direction"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.extra: dict[str, object] = {"run_id": "picture_direction"}

    def write_artifact(self, data, media_type="application/json", **kwargs):
        name = f"art_{len(self.data)}"
        self.data[name] = data
        return ArtifactRef(artifact_id=name, tenant_id=self.tenant_id, object_key=name,
                           sha256="0" * 64, media_type=media_type)  # fmt: skip

    def read_bytes(self, artifact_id: str) -> bytes:
        return self.data[artifact_id]


def _hit(number: int, tags: str) -> dict[str, object]:
    return {
        "id": number, "tags": tags, "duration": 12, "pageURL": f"https://pixabay.com/{number}/",
        "videos": {"medium": {"url": f"https://cdn.pixabay.com/video-{number}.mp4",
                              "thumbnail": f"https://cdn.pixabay.com/thumb-{number}.jpg",
                              "width": 1920, "height": 1080, "size": 1000}},
    }  # fmt: skip


def _scene(number: int, sentence: str, subject: str) -> dict[str, object]:
    return {"scene_id": f"scene_{number}", "main_subject": subject, "sentence": sentence,
            "context": "home", "shot_size": "wide", "exclude_terms": [],
            "visual_query": subject, "visual_queries": [subject]}  # fmt: skip


def _idea(number: int, *searches: str) -> dict[str, object]:
    return {"id": f"scene_{number}", "see": f"idea {number}", "wrong": "gloom",
            "searches": list(searches)}  # fmt: skip


def _ids(prompt: str) -> list[str]:
    found = re.search(r"Candidate ids in image order: (\[.*?\])\.", prompt, flags=re.S)
    return json.loads(found.group(1)) if found else []


def _review(clip: str, score: float = 9, **flags) -> dict[str, object]:
    return {"id": clip, "score": score, "obviously_else": False, "setting_ok": True,
            "against_words": False, "mood_ok": True, "shot_size": "wide"} | flags  # fmt: skip


class Studio:
    """A fake library and a fake model. `wrong` are the clips the checker turns down."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, library: dict[str, list[dict]]) -> None:
        self.library = library
        self.ideas: object = {"world": "a bright kitchen", "shots": []}
        self.review: Callable[[str], dict[str, object]] = _review
        self.wrong: set[int] = set()
        self.weak: set[int] = set()
        self.check_breaks = False
        self.new_ideas: list[dict[str, object]] = []
        self.outside: list[str] = []
        self.calls: list[tuple[str, str]] = []
        self.searched: list[str] = []
        self.looked_at: list[tuple[float, float, str]] = []
        self.photos: list[int] = []
        self.photo_scenes: list[dict[str, object]] = []
        self.ctx = Context()
        studio = self

        class Client:
            def __init__(self, **kwargs: object) -> None:
                pass

            def request_json(self, method, url, **kwargs):
                query = parse_qs(urlsplit(url).query)
                studio.searched.append(query["q"][0])
                first = "/videos/" in url and query["page"] == ["1"]
                hits = studio.library.get(query["q"][0], []) if first else []
                return {"hits": hits}, SimpleNamespace(provider_request_id="stub")

            def request(self, method, url, **kwargs):
                return SimpleNamespace(status=200, body=url.encode())

        def vision(ctx, *, prompt, images, idempotency_key, max_tokens=400):
            return studio.answer(prompt, images)

        monkeypatch.setenv("VP_PICTURE_DIRECTION", "on")
        monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
        monkeypatch.setattr(pixabay, "stock_vision_text", vision)
        monkeypatch.setattr(pixabay, "resolve_secret", lambda name: "mock")
        monkeypatch.setattr(pixabay, "stock_video_has_motion", lambda data: True)
        monkeypatch.setattr(pixabay, "_SEARCH_CACHE", {})
        monkeypatch.setattr(pixabay, "_REQUEST_TIMESTAMPS", [])
        monkeypatch.setattr(pixabay, "_shown_frames", studio.frames)
        monkeypatch.setattr(openverse, "find_openverse_candidate", studio.photo)

    def frames(self, data, kind, to_s, from_s=0.0, aspect_ratio=""):
        self.looked_at.append((from_s, to_s, aspect_ratio))
        return (data, data, data)

    def photo(self, request, ctx, scene, **kwargs):
        if not self.photos:
            return None
        self.photo_scenes.append(scene)
        number = self.photos.pop(0)
        art = ctx.write_artifact(f"video-{number}".encode(), media_type="image/jpeg")
        return StockCandidate(clip=art, provider="openverse", licence_type="CC0",
                              attribution_required=False, retrieval_date="2026-12-28",
                              duration_s=6, provider_clip_id=str(number), media_kind="photo",
                              scene_id=str(scene["scene_id"]), grade="good")  # fmt: skip

    def answer(self, prompt: str, images: list[str]) -> tuple[int, str]:
        if "You are the picture editor" in prompt:
            again = "still open" in prompt
            self.calls.append(("rethink" if again else "direct", prompt))
            if again:
                return 200, json.dumps({"shots": self.new_ideas})
            if isinstance(self.ideas, int):
                return self.ideas, ""
            return 200, json.dumps(self.ideas)
        if ids := _ids(prompt):
            self.calls.append(("compare", prompt))
            return 200, json.dumps({"reviews": [self.review(i) for i in ids]})
        if "You choose the clips for several shots" in prompt:
            self.calls.append(("compare", prompt))
            rows = []
            for part in prompt.split("Shot id: ")[1:]:
                clips = re.findall(r"^Candidate id: (.*)$", part, re.M)
                rows.append({"id": json.loads(part.splitlines()[0]),
                             "reviews": [self.review(json.loads(c)) for c in clips]})  # fmt: skip
            return 200, json.dumps({"shots": rows})
        if "These pictures follow each other" in prompt:
            self.calls.append(("film", prompt))
            return 200, json.dumps({"outside": self.outside})
        clips = [json.loads(x) for x in re.findall(r"^(?:Clip|Item) id: (.*)$", prompt, re.M)]
        if self.check_breaks:
            return 500, ""
        if "say only what is really" in prompt:
            self.calls.append(("describe", prompt))
            return 200, json.dumps({"clips": [{"id": c, "things": "a thing"} for c in clips]})
        self.calls.append(("judge", prompt))
        import base64

        rows = []
        for number, shot in enumerate(clips):
            address = base64.b64decode(images[number * 3]).decode()
            clip = int(re.search(r"video-(\d+)", address).group(1))
            rows.append({"id": shot, "shows": "none" if clip in self.weak else "thing",
                         "different_thing": False, "against_words": clip in self.wrong,
                         "text_card": False, "brand": False, "words_visible": "yes",
                         "reason": "seen"})  # fmt: skip
        return 200, json.dumps({"items": rows})

    def run(self, *scenes: dict[str, object]):
        result = pixabay.PixabayStock(self.ctx).execute(
            StockSearchRequest(tenant_id="tenant_default", job_id="picture_direction",
                               queries=("x",), aspect_ratio="16:9", scenes=scenes)
        )  # fmt: skip
        assert len(result["artifacts"]) == len(result["candidates"]) == len(scenes)
        return result["candidates"]


def _trail(studio: Studio) -> list[tuple[str, str]]:
    return [(row["rung"], row["verdict"]) for row in studio.ctx.extra["stock_picture_checks"]]


def _names(calls: list[tuple[str, str]]) -> list[str]:
    return [name for name, _ in calls]


COFFEE = _scene(1, "Pour the water slowly for more aroma.", "coffee mug")
MORNING = _scene(2, "Walking in daylight wakes you up.", "winter path")


def test_an_idea_beats_the_planned_subject(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"coffee mug": [_hit(MUG, "coffee, mug")],
                                  "pouring kettle": [_hit(POUR, "pouring, kettle")]})  # fmt: skip
    studio.ideas = {"world": "a bright kitchen", "shots": [_idea(1, "pouring kettle")]}
    studio.review = lambda clip: _review(clip, 9 if clip == str(POUR) else 5)
    (chosen,) = studio.run(COFFEE)
    assert (chosen.provider_clip_id, chosen.grade) == (str(POUR), "good")
    prompt = dict(studio.calls)["compare"]
    assert "Pour the water slowly" in prompt and "a bright kitchen" in prompt
    assert "coffee mug" not in prompt  # the search word is never part of the question
    assert _names(studio.calls) == ["direct", "compare", "describe", "judge"]


def test_gloomy_light_loses_against_a_bright_clip(monkeypatch) -> None:
    library = {"winter path": [_hit(GLOOMY, "winter, path"), _hit(BRIGHT, "path, winter")]}
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "a bright morning", "shots": [_idea(2, "winter path")]}
    studio.review = lambda clip: _review(clip, 8, mood_ok=clip != str(GLOOMY))
    (chosen,) = studio.run(MORNING)
    assert (chosen.provider_clip_id, chosen.grade) == (str(BRIGHT), "good")


def test_only_gloomy_clips_are_marked_and_missing_answers_count_as_no(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(GLOOMY, "winter, path")]})
    studio.ideas = {"world": "a bright morning", "shots": [_idea(2, "winter path")]}
    studio.review = lambda clip: {k: v for k, v in _review(clip).items() if k != "mood_ok"}
    (chosen,) = studio.run(MORNING)
    assert (chosen.provider_clip_id, chosen.grade) == (str(GLOOMY), "weak")


def test_what_the_checker_finds_wrong_is_replaced(monkeypatch) -> None:
    library = {"winter path": [_hit(GLOOMY, "winter, path"), _hit(BRIGHT, "path, winter")]}
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "w", "shots": [_idea(2, "winter path")]}
    studio.review = lambda clip: _review(clip, 10 if clip == str(GLOOMY) else 9)
    studio.wrong = {GLOOMY}
    (chosen,) = studio.run(MORNING)
    assert (chosen.provider_clip_id, chosen.grade) == (str(BRIGHT), "good")
    assert _trail(studio) == [("first", "wrong"), ("next clip", "fits")]


def test_a_picture_against_the_words_is_never_shown(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(GLOOMY, "winter, path")]})
    studio.ideas = {"world": "w", "shots": [_idea(2, "winter path")]}
    studio.wrong = {GLOOMY}
    (chosen,) = studio.run(MORNING)
    assert (chosen.media_kind, chosen.grade) == ("card", "card")


def test_new_ideas_know_why_the_last_picture_failed(monkeypatch) -> None:
    library = {"winter path": [_hit(GLOOMY, "winter, path")],
               "sunny park": [_hit(BRIGHT, "sunny, park")]}  # fmt: skip
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "a bright morning", "shots": [_idea(2, "winter path")]}
    studio.new_ideas = [_idea(2, "sunny park")]
    studio.wrong = {GLOOMY}
    (chosen,) = studio.run(MORNING)
    assert (chosen.provider_clip_id, chosen.grade) == (str(BRIGHT), "good")
    prompt = dict(studio.calls)["rethink"]
    assert '"tried": "idea 2", "why_not": "seen"' in prompt and "a bright morning" in prompt
    assert _trail(studio) == [("first", "wrong"), ("new idea", "fits")]


def test_an_idea_that_fits_the_same_words_helps_the_other_shot(monkeypatch) -> None:
    library = {"winter path": [_hit(GLOOMY, "winter, path")],
               "sunny park": [_hit(BRIGHT, "sunny, park"), _hit(5, "park, sunny")]}  # fmt: skip
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "w", "shots": [_idea(1, "winter path"), _idea(2, "sunny park")]}
    studio.wrong = {GLOOMY}
    words = str(MORNING["sentence"])
    chosen = studio.run(_scene(1, words, "winter path"), _scene(2, words, "winter path"))
    assert [c.grade for c in chosen] == ["good", "good"]
    assert {c.provider_clip_id for c in chosen} == {str(BRIGHT), "5"}
    assert ("same words", "fits") in _trail(studio)


def test_a_calm_shot_of_the_world_is_the_last_answer(monkeypatch) -> None:
    library = {"winter path": [_hit(GLOOMY, "winter, path")],
               "city street": [_hit(BRIGHT, "city, street")]}  # fmt: skip
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "a calm city", "anywhere": ["city street"],
                    "shots": [_idea(2, "winter path")]}  # fmt: skip
    studio.wrong = {GLOOMY}
    (chosen,) = studio.run(MORNING)
    assert (chosen.provider_clip_id, chosen.grade) == (str(BRIGHT), "good")
    assert _trail(studio)[-1] == ("world", "fits")


def test_a_photo_comes_after_every_clip_and_before_a_calm_shot(monkeypatch) -> None:
    library = {"winter path": [_hit(GLOOMY, "winter, path")],
               "city street": [_hit(BRIGHT, "city, street")]}  # fmt: skip
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "a calm city", "anywhere": ["city street"],
                    "shots": [_idea(2, "winter path")]}  # fmt: skip
    studio.wrong, studio.photos = {GLOOMY}, [77]
    (chosen,) = studio.run(MORNING)
    assert (chosen.provider, chosen.media_kind, chosen.grade) == ("openverse", "photo", "good")
    assert _trail(studio) == [("first", "wrong"), ("photo", "fits")]
    assert studio.photo_scenes[0]["searches"] == ("winter path",)


def test_a_clip_that_fits_wins_over_a_better_photo(monkeypatch) -> None:
    studio = Studio(monkeypatch, {})
    studio.ideas = {"world": "w", "shots": [_idea(2, "winter path")]}
    studio.review = lambda clip: _review(clip, 8 if clip == "50" else 6 if clip == "51" else 7)
    clip = _hit(51, "winter, path")
    photo = {"id": 50, "tags": "winter, path", "largeImageURL": "https://cdn.pixabay.com/video-50",
             "webformatURL": "https://cdn.pixabay.com/thumb-50.jpg"}  # fmt: skip
    pages = {"videos1": [clip], "videos2": [_hit(52, "winter, path")], "photos1": [photo]}

    class Client:
        def __init__(self, **kwargs) -> None: ...

        def request_json(self, method, url, **kwargs):
            kind = "videos" if "/videos/" in url else "photos"
            page = parse_qs(urlsplit(url).query)["page"][0]
            return {"hits": pages.get(kind + page, [])}, None

        def request(self, method, url, **kwargs):
            return SimpleNamespace(status=200, body=url.encode())

    monkeypatch.setattr(pixabay, "ProviderHTTPClient", Client)
    (chosen,) = studio.run(MORNING)
    assert (chosen.media_kind, chosen.provider_clip_id) == ("video", "52")


def _last_look(studio: Studio, monkeypatch, shots: list[tuple[dict, int, str]]):
    """The cut is done: for every shot its scene, its clip and the words heard over it."""
    rows = {}
    for scene, number, words in shots:
        name = str(scene["scene_id"])
        art = studio.ctx.write_artifact(f"video-{number}".encode(), media_type="video/mp4")
        clip = StockCandidate(clip=art, provider="pixabay", licence_type="x", duration_s=12,
                              attribution_required=False, retrieval_date="x", grade="good",
                              provider_clip_id=str(number), scene_id=name)  # fmt: skip
        rows[name] = {"words": words, "before": "b", "after": "a", "from_s": 2.0, "to_s": 5.0,
                      "length_s": 3.5, "clip": clip.model_dump(mode="json")}  # fmt: skip
    direction = direct.as_data(
        direct.Direction("a bright home", {"scene_1": direct.Idea("pouring", "", ("kettle",))})
    )
    result = pixabay.PixabayStock(studio.ctx).execute(
        StockSearchRequest(
            tenant_id="tenant_default", job_id="picture_direction", queries=("x",),
            aspect_ratio="9:16", scenes=[scene for scene, _, _ in shots],
            representation_rules={"excluded_pixabay_ids": [str(n) for _, n, _ in shots]},
            params={"last_look": {"direction": direction, "shots": rows}},
        )
    )  # fmt: skip
    return StockSearchResult.model_validate(result)


def test_the_last_look_replaces_only_what_goes_against_the_spoken_words(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"kettle": [_hit(MUG, "kettle"), _hit(POUR, "kettle")]})
    studio.wrong, studio.weak = {MUG}, {GLOOMY}
    result = _last_look(
        studio, monkeypatch, [(COFFEE, MUG, "pour it slowly"), (MORNING, GLOOMY, "and wakes")]
    )
    (better,) = result.candidates
    assert (better.scene_id, better.provider_clip_id, better.grade) == ("scene_1", "4", "good")
    assert [a.artifact_id for a in result.artifacts] == [better.clip.artifact_id]
    # No new direction, no question about the whole film, and the exact words of the cut.
    assert not {"direct", "film", "rethink"} & set(_names(studio.calls))
    assert "pour it slowly" in dict(studio.calls)["judge"]
    # First the seconds in the cut, then the first seconds of the new clip, as long as the shot.
    assert studio.looked_at == [(2.0, 5.0, "9:16"), (2.0, 5.0, "9:16"), (0.0, 3.5, "9:16")]
    (checks,) = result.metrics
    assert [(r["scene_id"], r["verdict"]) for r in checks.detail["rows"]] == [
        ("scene_1", "wrong"), ("scene_2", "weak"), ("scene_1", "fits")]  # fmt: skip


def test_the_last_look_takes_a_card_when_nothing_else_is_left(monkeypatch) -> None:
    studio = Studio(monkeypatch, {})
    studio.wrong = {MUG}
    (better,) = _last_look(studio, monkeypatch, [(COFFEE, MUG, "pour it")]).candidates
    assert (better.media_kind, better.grade) == ("card", "card")


def test_a_last_look_without_answers_changes_nothing(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"kettle": [_hit(POUR, "kettle")]})
    studio.check_breaks = True
    assert _last_look(studio, monkeypatch, [(COFFEE, MUG, "pour it")]).candidates == ()


def test_the_ideas_are_saved_for_the_last_look(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(BRIGHT, "winter, path")]})
    studio.ideas = {"world": "w", "anywhere": ["city"], "shots": [_idea(2, "winter path")]}
    result = pixabay.PixabayStock(studio.ctx).execute(
        StockSearchRequest(tenant_id="tenant_default", job_id="picture_direction",
                           queries=("x",), aspect_ratio="16:9", scenes=[MORNING])
    )  # fmt: skip
    saved = StockSearchResult.model_validate(result).model_dump(mode="json")["metrics"]
    direction = direct.from_data(next(m["detail"] for m in saved if m["code"] == "picture_direction"))
    assert direction == direct.Direction(
        "w", {"scene_2": direct.Idea("idea 2", "gloom", ("winter path",))}, ("city",)
    )


def _film(monkeypatch, shots: int, spare: int = 0) -> tuple[Studio, list[dict[str, object]]]:
    names = ["alpha", "bravo", "delta", "echo", "golf", "hotel", "india", "kilo"][:shots]
    library = {name: [_hit(10 * n, name), *[_hit(10 * n + 1, name)] * spare]
               for n, name in enumerate(names, 1)}  # fmt: skip
    studio = Studio(monkeypatch, library)
    studio.ideas = {"world": "w", "shots": [_idea(n, name) for n, name in enumerate(names, 1)]}
    return studio, [_scene(n, f"Sentence {n}.", name) for n, name in enumerate(names, 1)]


def test_too_many_doubtful_pictures_stop_the_run_before_the_voice(monkeypatch) -> None:
    from vp.failures import PipelineFailure

    studio, scenes = _film(monkeypatch, 8)
    studio.weak = {10, 20}  # 2 of 8: allowed, and marked
    assert [c.grade for c in studio.run(*scenes)].count("weak") == 2
    studio.weak = {10, 20, 30}
    with pytest.raises(PipelineFailure, match="3 of 8 shots have no picture that fits") as stop:
        studio.run(*scenes)
    assert set(stop.value.detail["doubtful_scenes"]) == {"scene_1", "scene_2", "scene_3"}


def test_a_picture_from_another_film_is_replaced(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch, 4, spare=1)
    studio.outside = ["scene_2"]
    chosen = studio.run(*scenes)
    assert [c.provider_clip_id for c in chosen] == ["10", "21", "30", "40"]
    studio.outside = ["scene_1", "scene_2", "scene_3"]  # nearly all: a misreading
    assert [c.provider_clip_id for c in studio.run(*scenes)] == ["10", "20", "30", "40"]


def test_an_unreadable_answer_is_asked_for_once_more(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(BRIGHT, "winter, path")]})
    studio.ideas = {"world": "w", "shots": [_idea(2, "winter path")]}
    fake, broken = pixabay.stock_vision_text, []

    def first_broken(ctx, *, prompt, **kwargs):
        if _ids(prompt) and not broken:
            broken.append(kwargs["idempotency_key"])
            return 200, "sorry"
        if _ids(prompt):
            assert kwargs["idempotency_key"] == broken[0] + ":again"
        return fake(ctx, prompt=prompt, **kwargs)

    monkeypatch.setattr(pixabay, "stock_vision_text", first_broken)
    assert studio.run(MORNING)[0].grade == "good" and broken


@pytest.mark.parametrize("problem", ["weak", "no answer"])
def test_the_checker_can_only_take_away(monkeypatch, problem: str) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(BRIGHT, "winter, path")]})
    studio.ideas = {"world": "w", "shots": [_idea(2, "winter path")]}
    studio.weak = {BRIGHT} if problem == "weak" else set()
    studio.check_breaks = problem == "no answer"
    (chosen,) = studio.run(MORNING)
    assert chosen.grade == "weak"


def test_a_related_clip_is_better_than_a_text_card(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(BRIGHT, "winter, path")]})
    studio.ideas = {"world": "w", "shots": [_idea(2, "winter path")]}
    studio.review = lambda clip: _review(clip, 4)
    (chosen,) = studio.run(MORNING)
    assert (chosen.media_kind, chosen.grade) == ("video", "weak")
    studio.review = lambda clip: _review(clip, 4, against_words=True)
    pixabay._SEARCH_CACHE.clear()
    (chosen,) = studio.run(MORNING)
    assert chosen.media_kind == "card"


@pytest.mark.parametrize("broken", [500, {"shots": "none"}, {"world": "w", "shots": []}])
def test_without_ideas_the_planned_subject_is_used_and_still_checked(monkeypatch, broken) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(GLOOMY, "winter, path"),
                                                  _hit(BRIGHT, "path, winter")]})  # fmt: skip
    studio.ideas = broken
    studio.review = lambda clip: _review(clip, 10 if clip == str(GLOOMY) else 8)
    studio.wrong = {GLOOMY}
    (chosen,) = studio.run(MORNING)
    assert chosen.provider_clip_id == str(BRIGHT)
    assert "The scene should show: winter path." in dict(studio.calls)["compare"]


@pytest.mark.parametrize("kind", ["UNKNOWN_OUTCOME", "BUDGET_BLOCKED"])
def test_a_lost_answer_is_survived_but_a_spending_limit_stops(monkeypatch, kind: str) -> None:
    from vp.failures import FailureType, PipelineFailure

    studio = Studio(monkeypatch, {"winter path": [_hit(BRIGHT, "winter, path")]})
    fake = pixabay.stock_vision_text

    def fails(ctx, *, prompt, **kwargs):
        if _ids(prompt):
            return fake(ctx, prompt=prompt, **kwargs)
        raise PipelineFailure(getattr(FailureType, kind), "x")

    monkeypatch.setattr(pixabay, "stock_vision_text", fails)
    if kind == "UNKNOWN_OUTCOME":
        assert studio.run(MORNING)[0].grade == "weak"  # chosen, but not checked
    else:
        with pytest.raises(PipelineFailure):
            studio.run(MORNING)


def test_the_switch_turns_everything_off(monkeypatch) -> None:
    studio = Studio(monkeypatch, {"winter path": [_hit(BRIGHT, "winter, path")]})
    monkeypatch.setenv("VP_PICTURE_DIRECTION", "off")
    (chosen,) = studio.run(MORNING)
    assert chosen.grade == "good" and _names(studio.calls) == ["compare"]


def test_no_clip_is_used_twice(monkeypatch) -> None:
    clips = [_hit(BRIGHT, "winter, path"), _hit(GLOOMY, "path, winter")]
    studio = Studio(monkeypatch, {"winter path": clips})
    studio.ideas = {"world": "w", "shots": [_idea(1, "winter path"), _idea(2, "winter path")]}
    chosen = studio.run(_scene(1, "One.", "winter path"), _scene(2, "Two.", "winter path"))
    assert len({c.provider_clip_id for c in chosen}) == 2


def test_names_and_long_phrases_are_never_searched() -> None:
    raw = [
        "Lahore",
        "pouring  kettle",
        "Pouring kettle",
        "a very long search phrase",
        "چائے",
        "tea",
    ]
    assert direct._searches(raw, "Tea in Lahore is famous.") == ("pouring kettle", "tea")


def test_neighbouring_words_come_from_other_sentences() -> None:
    scenes = [
        _scene(1, "A.", "x"),
        _scene(2, "A.", "x"),
        _scene(3, "B.", "x"),
        _scene(4, "C.", "x"),
    ]
    lines = direct.lines_of(scenes)
    assert lines["scene_1"] == lines["scene_2"] == Line("A.", "", "B.")
    assert lines["scene_3"] == Line("B.", "A.", "C.")


def test_many_requests_wait_instead_of_stopping(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(pixabay.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(pixabay.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(pixabay, "_REQUEST_TIMESTAMPS", [])
    for _ in range(250):
        pixabay._wait_for_rate_limit()
    assert 1120 < clock[0] < 1121


def test_the_checked_pictures_come_from_the_file_itself(tmp_path) -> None:
    from vp.media.ffmpeg import ffprobe, run_ffmpeg

    film, photo = tmp_path / "a.mp4", tmp_path / "a.jpg"
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc=s=320x180:d=2", str(film)])
    run_ffmpeg(["-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1", str(photo)])
    frames = pixabay._shown_frames(film.read_bytes(), "video", 2.0)
    assert len(set(frames)) == 3 and all(f.startswith(b"\xff\xd8") for f in frames)
    assert len(pixabay._shown_frames(photo.read_bytes(), "photo", 6.0)) == 1
    # A wide clip in a tall video: only the middle is seen, so only the middle is judged.
    tall = pixabay._shown_frames(film.read_bytes(), "video", 2.0, 1.0, "9:16")
    (tmp_path / "tall.jpg").write_bytes(tall[0])
    shown = ffprobe(tmp_path / "tall.jpg")
    assert abs(shown.width / shown.height - 9 / 16) < 0.01
    assert pixabay._shown_frames(b"broken", "video", 5.0) == ()
