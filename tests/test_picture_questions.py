"""Picture questions through OpenRouter: one model, booked first, few cents. No network."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from m1_helpers import make_ctx
from test_picture_direction import Studio, _hit, _idea, _scene
from vp.db.models import Job, LedgerEntry
from vp.failures import FailureType, PipelineFailure
from vp.ledger.estimate import openrouter_picture_reserve_minor
from vp.ledger.service import LedgerService
from vp.profiles.stack_profile import load_stack_profile
from vp.providers import pixabay
from vp.visuals import direct, picture_questions
from vp.visuals.picture_questions import PICTURE_MODEL

ROOT = Path(__file__).resolve().parents[1]
JOB = "job_pictures"


def _reply(text: str = '{"ok": 1}', **changes) -> httpx.Response:
    body = {
        "model": f"{PICTURE_MODEL}-20260922",
        "choices": [{"message": {"content": text}}],
        "usage": {"cost": 0.0016},
    }
    return httpx.Response(200, json=body | changes)


@pytest.fixture
def desk(session, targets, tmp_path, monkeypatch):
    """`ask(question)` as the stock step asks; `replies` are used in order, then a good one."""
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    session.add(Job(id=JOB, tenant_id="tenant_default", state="running"))
    session.commit()
    LedgerService.register_for_job(JOB, LedgerService(session, targets, job_id=JOB))
    sent: list[httpx.Request] = []
    replies: list[httpx.Response | Exception] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        reply = replies.pop(0) if replies else _reply()
        if isinstance(reply, Exception):
            raise reply
        return reply

    ctx = make_ctx(tmp_path, JOB, httpx.MockTransport(handler), monkeypatch)
    monkeypatch.delenv("OLLAMA_API_KEY")
    ctx.job_id = JOB

    def ask(question: str = "Which clip fits?", images=()) -> tuple[int, str]:
        encoded = [base64.b64encode(image).decode() for image in images]
        return pixabay.stock_vision_text(
            ctx, prompt=question, images=encoded, idempotency_key=f"picture_judge:{question}"
        )

    def entries() -> list[LedgerEntry]:
        return list(
            session.scalars(select(LedgerEntry).where(LedgerEntry.provider_id == "openrouter"))
        )

    yield SimpleNamespace(ask=ask, sent=sent, replies=replies, entries=entries, ctx=ctx)
    LedgerService.clear_registry()


def test_one_named_model_answers_and_the_call_is_booked(desk) -> None:
    prompt = "Look.\n[picture 1]\nand\n[picture 2]\nNow answer."
    assert desk.ask(prompt, (b"one", b"two")) == (200, '{"ok": 1}')
    (request,) = desk.sent
    assert request.url.host == "openrouter.ai"
    body = json.loads(request.content)
    assert body["model"] == PICTURE_MODEL
    assert (body["provider"]["only"], body["provider"]["allow_fallbacks"]) == (["openai"], False)
    kinds = [part["type"] for part in body["messages"][0]["content"]]
    assert kinds == ["text", "image_url", "text", "image_url", "text"]
    (entry,) = desk.entries()
    assert (entry.state, entry.estimated_minor, entry.settled_minor) == ("SETTLED", 1, 1)
    assert entry.idempotency_key.startswith("picture-judge:")


def test_a_finished_question_is_not_paid_again(desk) -> None:
    assert desk.ask() == desk.ask()
    assert len(desk.sent) == len(desk.entries()) == 1


@pytest.mark.parametrize("status", [401, 402, 403, 429])
def test_a_refused_question_costs_nothing_and_can_be_sent_again(desk, status) -> None:
    desk.replies.append(httpx.Response(status, json={"error": {"message": "no"}}))
    assert desk.ask() == (status, "")
    assert [(e.state, e.settled_minor) for e in desk.entries()] == [("FAILED", 0)]
    assert desk.ask() == (200, '{"ok": 1}')
    assert sorted(e.state for e in desk.entries()) == ["FAILED", "SETTLED"]


def test_a_lost_or_foreign_answer_is_empty_booked_and_not_sent_again(desk) -> None:
    desk.replies += [httpx.ReadTimeout("late"), _reply(model="meta/other")]
    assert desk.ask("one") == (200, "")
    assert desk.ask("one") == (200, "")
    assert desk.ask("two") == (200, "")
    assert len(desk.sent) == 2
    assert picture_questions.booked_minor(pixabay.ProviderHTTPClient(
        allowed_hosts=("openrouter.ai",), run_id=JOB), JOB) == 2  # fmt: skip


def test_the_questions_of_one_video_stop_at_their_limit(desk) -> None:
    # Almost a whole cent each: cheaper questions are added up (`vp.ledger.added_up`).
    desk.replies += [
        _reply(usage={"cost": 0.0094}) for _ in range(picture_questions.MOST_FOR_A_VIDEO)
    ]
    before = picture_questions.MOST_FOR_A_VIDEO - picture_questions.KEPT_FOR_THE_LAST_LOOK
    for number in range(before + 3):
        desk.ask(f"question {number}")
    assert len(desk.sent) == before
    assert desk.ask("one more") == (200, "")  # no answer, and so never "fits"
    desk.ctx.extra["last_look"] = True
    for number in range(picture_questions.KEPT_FOR_THE_LAST_LOOK + 3):
        desk.ask(f"last look {number}")
    assert len(desk.sent) == picture_questions.MOST_FOR_A_VIDEO


def test_our_own_spending_limits_still_stop_the_run(desk, tmp_path) -> None:
    approval = tmp_path / "approvals" / f"{JOB}.json"
    approval.write_text(json.dumps(json.loads(approval.read_text()) | {"max_budget_minor": 1}))
    desk.ask("one")
    with pytest.raises(PipelineFailure):
        desk.ask("two")


def test_a_full_question_is_still_reserved_at_one_cent() -> None:
    for pictures in (direct.COMPARE_PICTURES, direct.CHECK_BATCH * 3):
        assert openrouter_picture_reserve_minor(
            model=PICTURE_MODEL, input_chars=12_000, pictures=pictures,
            output_tokens=picture_questions.MAX_OUTPUT_TOKENS,
        ) == 1  # fmt: skip


def test_the_profile_names_the_model_that_answers() -> None:
    profile = load_stack_profile(ROOT / "config/profiles/openai_elevenlabs_pixabay.yaml")
    assert profile.bindings["stock_broll"].model == PICTURE_MODEL
    assert "OLLAMA_API_KEY" not in profile.secret_refs.values()


def _film(monkeypatch, shots: int = 18) -> tuple[Studio, list[dict]]:
    names = [f"thing{chr(97 + n)}" for n in range(shots)]
    library = {
        name: [_hit(1000 + 10 * n + k, name) for k in range(8)] for n, name in enumerate(names)
    }
    studio = Studio(monkeypatch, library)
    # The real wait for a free place has its own test; here it would only take a minute.
    monkeypatch.setattr(pixabay, "_wait_for_rate_limit", lambda: None)
    studio.ideas = {"world": "w", "shots": [_idea(n, name) for n, name in enumerate(names)]}
    return studio, [_scene(n, f"Sentence {n}.", name) for n, name in enumerate(names)]


def test_eighteen_shots_need_few_questions(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch)
    chosen = studio.run(*scenes)
    assert {clip.grade for clip in chosen} == {"good"}
    names = [name for name, _ in studio.calls]
    assert (names.count("compare"), names.count("describe"), names.count("judge")) == (5, 3, 3)
    assert len(names) == 13  # with one direction and one look at the whole film


def test_shots_without_a_strong_clip_and_doubtful_ones_stay_within_the_limit(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch)
    from test_picture_direction import _review

    studio.review = lambda clip: _review(clip, 7)
    studio.wrong = {1000, 1010, 1020, 1030}  # the first clip of four shots
    chosen = studio.run(*scenes)
    assert {clip.grade for clip in chosen} == {"good"}
    assert not {clip.provider_clip_id for clip in chosen} & {"1000", "1010", "1020", "1030"}
    limit = picture_questions.MOST_FOR_A_VIDEO - picture_questions.KEPT_FOR_THE_LAST_LOOK
    assert len(studio.calls) <= limit


def test_a_shot_missing_in_a_shared_answer_asks_alone(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch, 3)
    whole = studio.answer

    def forgets(prompt: str, images: list[str]) -> tuple[int, str]:
        status, text = whole(prompt, images)
        if "You choose the clips for several shots" in prompt:
            text = json.dumps({"shots": json.loads(text)["shots"][:2]})
        return status, text

    studio.answer = forgets
    assert [clip.grade for clip in studio.run(*scenes)] == ["good"] * 3
    assert sum("Candidate ids in image order" in prompt for _, prompt in studio.calls) == 1


def _tagged(number: int, tags: str, width: int = 960, height: int = 540) -> dict:
    hit = _hit(number, tags)
    return hit | {"videos": {"tiny": {"width": width, "height": height}}}


def test_the_clips_that_show_the_idea_come_first_and_strangers_are_left_out() -> None:
    scene = {"see": "Applicants wait for a job interview in an office",
             "searches": ["job applicants", "job interview"], "exclude_terms": ["cartoon"]}  # fmt: skip
    hits = [
        _tagged(1, "ants, insects, job, nature"),
        _tagged(2, "office, meeting, job, waiting"),
        _tagged(3, "job, applicants, office, interview"),
        _tagged(4, "job, office, interview", 540, 960),
        _tagged(5, "job, office, cartoon"),
        _tagged(6, "beach, woman, holiday"),
    ]
    found = pixabay.idea_hits(hits, "job applicants", scene, "16:9")
    assert [hit["id"] for hit in found] == [3, 2]
    upright = pixabay.idea_hits(hits, "job applicants", scene, "9:16")
    assert 4 in [hit["id"] for hit in upright]


def test_a_directed_shot_is_not_searched_by_its_plain_old_subject(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch, 3)
    for scene in scenes:
        scene["visual_queries"], scene["main_subject"] = ["woman"], "woman"
    studio.run(*scenes)
    assert "woman" not in studio.searched
    assert len(studio.searched) == len(set(studio.searched))  # no search is made twice


def test_a_country_counts_only_when_the_words_name_it() -> None:
    assert "ONLY if the words name it" in " ".join(direct._DIRECT.split())
    assert "a fault only if the words name one" in direct._COMPARE


def test_every_preview_is_loaded_once(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch, 4)
    shared = [_hit(500 + k, "thinga thingb thingc thingd") for k in range(6)]
    studio.library = dict.fromkeys(studio.library, shared)
    loaded: list[str] = []
    request = pixabay.ProviderHTTPClient.request

    def counted(self, method, url, **kwargs):
        loaded.append(url)
        return request(self, method, url, **kwargs)

    monkeypatch.setattr(pixabay.ProviderHTTPClient, "request", counted)
    studio.run(*scenes)
    previews = [url for url in loaded if "thumb" in url or "preview" in url] or loaded
    assert len(loaded) <= len(shared) + len(scenes) * 2, previews


def test_without_money_nothing_is_searched_or_loaded_for_a_question(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch, 4)
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setattr(picture_questions, "money_left", lambda *a, **k: False)
    with pytest.raises(PipelineFailure, match="no picture that fits"):
        studio.run(*scenes)
    assert "compare" not in [name for name, _ in studio.calls]
    assert not studio.searched


def _late_good_clip(studio: Studio, shots: int) -> None:
    """For the first `shots` shots only the eleventh clip fits; the first ten are just related."""
    from test_picture_direction import _review

    names = list(studio.library)
    for n in range(shots):
        studio.library[names[n]] = [_hit(5000 + 100 * n + k, names[n]) for k in range(11)]
    related = {str(5000 + 100 * n + k) for n in range(shots) for k in range(10)}
    studio.review = lambda clip: _review(clip, 5 if clip in related else 8)


@pytest.mark.parametrize("still_open", [1, 2])
def test_a_single_open_shot_is_searched_like_several(monkeypatch, still_open: int) -> None:
    studio, scenes = _film(monkeypatch, 4)
    _late_good_clip(studio, still_open)
    chosen = studio.run(*scenes)
    assert [clip.grade for clip in chosen] == ["good"] * 4
    assert [clip.provider_clip_id for clip in chosen[:still_open]] == ["5010", "5110"][:still_open]
    names = [name for name, _ in studio.calls]
    assert names.count("compare") == 3 and "rethink" not in names


def test_a_shot_whose_second_answer_is_lost_asks_alone_for_the_new_clips(monkeypatch) -> None:
    studio, scenes = _film(monkeypatch, 4)
    _late_good_clip(studio, 2)
    whole = studio.answer

    def loses(prompt: str, images: list[str]) -> tuple[int, str]:
        status, text = whole(prompt, images)
        lost = "You choose the clips for several shots" in prompt and '"5010"' in prompt
        return status, "" if lost else text

    studio.answer = loses
    assert [clip.provider_clip_id for clip in studio.run(*scenes)[:2]] == ["5010", "5110"]


@pytest.fixture
def pauses(monkeypatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(pixabay.time, "sleep", slept.append)
    return slept


def _refused(status: int) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": "no"}})


def test_a_busy_model_is_asked_again_after_a_pause(desk, pauses) -> None:
    desk.replies += [_refused(429), _refused(429)]
    question = {"prompt": "one", "images": [], "idempotency_key": "picture_judge:one"}
    assert pixabay.directed_vision_text(desk.ctx, **question) == (200, '{"ok": 1}')
    assert pauses == [5.0, 15.0]
    assert sorted(e.state for e in desk.entries()) == ["FAILED", "FAILED", "SETTLED"]
    desk.replies += [_refused(429)] * 9  # one pause is left for all other questions together
    for name in ("two", "three"):
        question = {"prompt": name, "images": [], "idempotency_key": f"picture_judge:{name}"}
        assert pixabay.directed_vision_text(desk.ctx, **question) == (429, "")
    assert pauses == [5.0, 15.0, 40.0] and len(desk.sent) == 6


@pytest.mark.parametrize(
    ("status", "kind", "says"),
    [
        (402, FailureType.BUDGET_BLOCKED, "no credit left"),
        (401, FailureType.FATAL, "check its key"),
        (404, FailureType.FATAL, "check its key"),
    ],
)
@pytest.mark.parametrize("question", ["several shots", "one clip for a video"])
def test_without_credit_or_key_the_run_stops_and_says_so(
    monkeypatch, pauses, status: int, kind: FailureType, says: str, question: str
) -> None:
    studio, scenes = _film(monkeypatch, 2 if question == "several shots" else 1)
    whole = studio.answer
    studio.answer = lambda prompt, images: (
        (status, "") if question in prompt else whole(prompt, images)
    )
    with pytest.raises(PipelineFailure, match=says) as stop:
        studio.run(*scenes)
    assert stop.value.failure_type is kind and not pauses


@pytest.mark.parametrize("status", [403, 429])
def test_one_refused_question_does_not_end_the_run_and_never_fits(
    monkeypatch, pauses, status: int
) -> None:
    studio, scenes = _film(monkeypatch, 1)
    whole = studio.answer
    studio.answer = lambda prompt, images: (
        (status, "") if "one clip for a video" in prompt else whole(prompt, images)
    )
    (chosen,) = studio.run(*scenes)  # one doubtful shot is always allowed
    assert chosen.grade == "card"


def test_a_model_that_refuses_everything_stops_before_the_voice_with_the_reason(
    monkeypatch, pauses
) -> None:
    studio, scenes = _film(monkeypatch, 4)
    studio.answer = lambda prompt, images: (429, "")
    with pytest.raises(PipelineFailure, match=r"no picture that fits.*refused: HTTP 429"):
        studio.run(*scenes)
    assert pauses == [5.0, 15.0, 40.0]
