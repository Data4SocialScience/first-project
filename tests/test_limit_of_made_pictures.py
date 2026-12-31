"""AI-made pictures: a known price, 12 orders and 20 cents for a video, never the film's money."""

from __future__ import annotations

import json
from collections.abc import Callable
from types import SimpleNamespace

import httpx
import pytest

from test_picture_questions import JOB, _reply, desk  # noqa: F401
from vp.failures import PipelineFailure
from vp.ledger import booking, made_pictures, shared
from vp.ledger.estimate import UnknownPrice, elevenlabs_minor
from vp.ledger.made_pictures import KEY, MOST_MINOR, MOST_ORDERS, PRICES_USD, orders_left
from vp.ledger.room import minor_left
from vp.providers import openrouter
from vp.providers.http import ProviderHTTPClient
from vp.visuals import picture_questions

CHEAP, DEAR = sorted(PRICES_USD, key=PRICES_USD.__getitem__)


@pytest.fixture
def shop(desk) -> SimpleNamespace:  # noqa: F811
    """`order(n)` sends one order without asking first; `left()` asks how many may be sent."""
    client = ProviderHTTPClient(
        allowed_hosts=("openrouter.ai",), run_id=JOB, transport=desk.ctx.extra["http_transport"]
    )

    def order(number: int, model: str = DEAR, reply: object = None) -> int:
        desk.replies.append(reply or _reply(usage={"cost": PRICES_USD[model]}))
        try:
            call = openrouter._send(
                client, "https://openrouter.ai/api/v1/images", "key", {"n": number},
                f"{KEY}:{number:03d}", made_pictures.reserve_minor(model),
            )  # fmt: skip
        finally:
            desk.replies.clear()  # an answer that nobody fetched
        return call.status

    def left(model: str = DEAR, **about: object) -> int:
        return orders_left(client, JOB, model, **about)  # type: ignore[arg-type]

    return SimpleNamespace(order=order, left=left, client=client, sent=desk.sent, desk=desk)


@pytest.mark.parametrize("model", [CHEAP, DEAR])
def test_a_video_gets_all_its_orders_and_not_one_more(shop, model: str) -> None:
    for number in range(MOST_ORDERS):
        assert shop.left(model) == MOST_ORDERS - number
        assert shop.order(number, model) == 200
    assert shop.left(model) == 0
    with pytest.raises(PipelineFailure, match="limit for made pictures is reached: 12 orders"):
        shop.order(99, model)
    assert len(shop.sent) == MOST_ORDERS
    booked = sum(e.settled_minor for e in shop.desk.entries())
    assert booked <= MOST_MINOR and booked >= MOST_ORDERS * PRICES_USD[model] * 100


def test_four_dear_orders_at_once_never_meet_the_limit_in_cents() -> None:
    each = PRICES_USD[DEAR] * 100 * openrouter.openrouter_minor(1) / 100
    for paid in range(MOST_ORDERS):
        on_their_way = min(4, MOST_ORDERS - paid)
        # Two cents are the most that adding up can put on made pictures too early.
        assert int(paid * each) + 2 + on_their_way * made_pictures.reserve_minor(DEAR) <= MOST_MINOR


def test_a_video_that_goes_on_gets_all_its_paid_pictures_and_sends_nothing(shop) -> None:
    for number in range(MOST_ORDERS):
        shop.order(number)
    sent = len(shop.sent)
    for number in range(MOST_ORDERS):
        key = f"{KEY}:{number:03d}"
        with booking.held():
            assert shop.left(key=key, before_voice_chars=10**6) == 1
            assert shop.order(number) == 200
    assert len(shop.sent) == sent
    assert shop.left(key=f"{KEY}:new") == 0


def test_a_refused_order_counts_for_nothing_and_a_lost_one_counts(shop) -> None:
    no_credit = httpx.Response(402, json={"error": {"message": "no credit"}})
    assert shop.order(0, reply=no_credit) == 402
    assert (shop.left(), shop.left(key=f"{KEY}:000")) == (MOST_ORDERS, MOST_ORDERS)
    with pytest.raises(PipelineFailure):
        shop.order(1, reply=httpx.ReadTimeout("late"))
    (lost,) = [e for e in shop.desk.entries() if e.state == "RECONCILING"]
    assert lost.reserved_minor == made_pictures.reserve_minor(DEAR)
    assert shop.left() == (MOST_MINOR - lost.reserved_minor) // made_pictures.reserve_minor(DEAR)


def test_orders_without_a_named_cost_stop_at_the_cents(shop) -> None:
    most = MOST_MINOR // made_pictures.reserve_minor(DEAR)
    for number in range(most):
        shop.order(number, reply=_reply(usage={}))
    assert most < MOST_ORDERS and shop.left() == 0
    with pytest.raises(PipelineFailure, match="limit for made pictures"):
        shop.order(99)


def test_a_model_without_a_price_is_refused(shop) -> None:
    with pytest.raises(UnknownPrice):
        shop.left("meta/muse-image-2")


@pytest.fixture
def approve(shop, tmp_path) -> Callable[[int], None]:
    path = tmp_path / "approvals" / f"{JOB}.json"

    def amount(minor: int) -> None:
        saved = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(saved | {"max_budget_minor": minor}), encoding="utf-8")

    return amount


def test_the_money_for_the_rest_of_the_film_is_kept_back(shop, approve) -> None:
    kept = made_pictures._KEPT_FOR_TEXTS + made_pictures._KEPT_FOR_THE_LAST_LOOK
    voice = 2 * elevenlabs_minor(1000)
    approve(kept + voice + 4)
    assert shop.left(before_voice_chars=1000) == 2  # two cents each
    assert shop.left(before_voice_chars=1000, last_look=True) == 8
    approve(kept + voice)
    assert shop.left(before_voice_chars=1000) == 0
    assert shop.left() == voice // 2 or shop.left() == MOST_MINOR // 2
    # Too little money leaves out the made pictures. It sends nothing and stops nothing.
    assert shop.sent == []


def test_every_limit_of_the_video_counts(shop, approve, monkeypatch) -> None:
    ledger = shop.client._get_ledger()
    assert minor_left(shop.client, JOB) == ledger.cap_for_job(JOB)  # less than the approved 1000
    monkeypatch.setattr(shared, "is_test_run", lambda _: True)
    monkeypatch.setattr(shared, "test_budget", lambda: {"expired": False, "left_minor": 7})
    assert minor_left(shop.client, JOB) == 7 and shop.left() == 0
    monkeypatch.setattr(shared, "test_budget", lambda: None)
    assert minor_left(shop.client, JOB) == 0
    monkeypatch.undo()


def test_without_the_record_nothing_is_ordered(shop, monkeypatch) -> None:
    monkeypatch.setattr(shared, "SPEND_DB_PATH", shared.path().with_name("gone.db"))
    assert shop.left() == 0


def test_made_pictures_take_nothing_from_the_picture_questions(shop) -> None:
    before = picture_questions.affordable(JOB)
    shop.desk.ask("one question")
    asked = picture_questions.booked_minor(shop.client, JOB)
    for number in range(MOST_ORDERS):
        shop.order(number)
    assert picture_questions.booked_minor(shop.client, JOB) == asked == 1
    assert picture_questions.affordable(JOB) == before - 1
