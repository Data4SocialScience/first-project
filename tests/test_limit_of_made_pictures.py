"""AI-made pictures: a known price, 12 orders and 40 cents for a video, never the film's money."""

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
from vp.ledger.made_pictures import (
    FOR_THE_OPENING,
    KEY,
    MOST_MINOR,
    MOST_ORDERS,
    PRICES_USD,
    opening_model,
    orders_left,
)
from vp.ledger.room import minor_left
from vp.providers import openrouter
from vp.providers.http import ProviderHTTPClient
from vp.visuals import picture_questions

CHEAP, DEAR, DEAREST = sorted(PRICES_USD, key=PRICES_USD.__getitem__)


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


def test_all_orders_fit_into_the_cents_also_when_all_are_on_their_way_at_once() -> None:
    """The three openings at the better model, and every other order at the usual one."""
    openings = 3 * made_pictures.reserve_minor(DEAREST)
    assert openings + (MOST_ORDERS - 3) * made_pictures.reserve_minor(DEAR) <= MOST_MINOR


def test_the_limit_is_what_the_coordinator_decided_and_the_openings_have_the_better_model() -> None:
    """2 January 2027: 40 cents, so that no film with a speaking person passes $3.00."""
    assert MOST_MINOR == 40 and MOST_ORDERS == 12
    assert FOR_THE_OPENING == DEAREST == opening_model(DEAR, "16:9") == opening_model(DEAR, "")
    assert opening_model(DEAR, "9:16") == DEAR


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


def test_a_refused_order_counts_for_nothing_and_a_lost_one_only_its_cents(shop) -> None:
    no_credit = httpx.Response(402, json={"error": {"message": "no credit"}})
    assert shop.order(0, reply=no_credit) == 402
    assert (shop.left(), shop.left(key=f"{KEY}:000")) == (MOST_ORDERS, MOST_ORDERS)
    with pytest.raises(PipelineFailure):
        shop.order(1, DEAREST, reply=httpx.ReadTimeout("late"))
    (lost,) = [e for e in shop.desk.entries() if e.state == "RECONCILING"]
    each = made_pictures.reserve_minor(DEAREST)
    assert lost.reserved_minor == each
    # The owner (1 January 2027): a server error must not use up an order. It may have been
    # charged, so its cents stay booked and the limit in money is as strict as before.
    more = MOST_MINOR // each - 1
    for number in range(2, 2 + more):  # the whole reserve is charged
        assert shop.order(number, DEAREST, reply=_reply(usage={})) == 200
    assert shop.left(DEAREST) == 0 and more + 1 < MOST_ORDERS
    entries = [e for e in shop.desk.entries() if e.state in shared.COUNTED_STATES]
    booked = sum(e.settled_minor or e.reserved_minor for e in entries)
    assert booked == each * (more + 1) and MOST_MINOR - each < booked <= MOST_MINOR


def test_lost_orders_leave_all_places_while_there_are_cents(shop) -> None:
    for number in range(3):
        with pytest.raises(PipelineFailure):
            shop.order(number, model=CHEAP, reply=httpx.ReadTimeout("late"))
    cents = MOST_MINOR - 3 * made_pictures.reserve_minor(CHEAP)
    assert shop.left(CHEAP) == min(MOST_ORDERS, cents // made_pictures.reserve_minor(CHEAP))


def test_a_dearer_model_stops_at_the_cents_before_the_orders(shop, monkeypatch) -> None:
    monkeypatch.setitem(PRICES_USD, DEAR, 0.05)
    most = MOST_MINOR // made_pictures.reserve_minor(DEAR)
    for number in range(most):
        shop.order(number, reply=_reply(usage={}))  # no named cost: the whole reserve stays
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
    assert shop.left() == min(voice // 2, MOST_ORDERS)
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
