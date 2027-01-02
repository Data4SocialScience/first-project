"""Every picture question of a video, asked through OpenRouter and booked before it is sent.

One model answers nearly all of them: `PICTURE_MODEL`, the same as `stock_broll.model` in the profile.
Luna was measured in Test A (28 December 2026): no mistake in eight Urdu items, the lowest cost.
It may not approve a clip alone; `vp.visuals.settle` decides what an answer is worth.

Luna does not see a wrong hand: three paid trials on 2 January 2027. `HAND_MODEL` looks at the hands
in the made openings. It noticed ten of ten wrong pictures and let all six good ones in, for 0.4
cents a picture.

A call is booked in whole cents, so the questions of several shots go together in one call. All
questions of one video share `MOST_FOR_A_VIDEO`. When that is used up, or an answer is lost, the
question stays without an answer, which counts as "not checked" and never as "fits".
"""

from __future__ import annotations

import re
from typing import Any

from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex
from vp.ledger import booking, made_pictures
from vp.ledger.estimate import openrouter_picture_reserve_minor
from vp.ledger.room import minor_left
from vp.observability import get_logger
from vp.providers import openrouter
from vp.providers.config import get_provider_config
from vp.providers.http import ProviderHTTPClient
from vp.providers.secrets import resolve_secret

PICTURE_MODEL = "openai/gpt-6-luna"
MAX_OUTPUT_TOKENS = 8000  # thinking counts here too
HANDS = "hands"  # the name of the one question that goes to another model
HAND_MODEL = "openai/gpt-6.1-terra"
_HAND_OUTPUT_TOKENS = 3000  # as in the trial
MOST_FOR_A_VIDEO = 60  # cents
KEPT_FOR_THE_LAST_LOOK = 12  # of them; the search before the voice may not use these

_KEY = "picture-"
_logger = get_logger("vp.visuals.picture_questions")


@booking.one_at_a_time
def booked_minor(client: ProviderHTTPClient, job_id: str) -> int:
    """What the picture questions of this video have cost so far, open ones at their reserve.

    Made pictures have a limit of their own (`vp.ledger.made_pictures`).
    """
    ledger = client._get_ledger()
    if ledger is None:
        return 0
    from sqlalchemy import select

    from vp.db.models import LedgerEntry

    entries = ledger.session.scalars(
        select(LedgerEntry).where(
            LedgerEntry.job_id == job_id,
            LedgerEntry.provider_id == openrouter.PROVIDER,
            LedgerEntry.idempotency_key.like(f"{_KEY}%"),
            LedgerEntry.idempotency_key.not_like(f"{made_pictures.KEY}%"),
            LedgerEntry.state.not_in(("FAILED", "RELEASED")),
        )
    )
    return sum(
        e.settled_minor if e.state == "SETTLED" else max(e.reserved_minor, e.estimated_minor)
        for e in entries
    )


def money_left(run_id: str, *, last_look: bool = False) -> bool:
    """Can one more question be paid? Without it, nothing needs to be loaded for one."""
    cfg = get_provider_config(openrouter.PROVIDER)
    client = ProviderHTTPClient(allowed_hosts=cfg.allowed_hosts, run_id=run_id)
    return booked_minor(client, run_id) < _limit(last_look)


@booking.one_at_a_time
def affordable(run_id: str, *, last_look: bool = False) -> int:
    """How many questions can be on their way at once without one taking another one's money.

    Each holds its whole reserve until its answer is booked, though it costs a quarter of that.
    So near a limit several at once would be refused where one after the other are not. Passing
    the limit of the day would even turn the kill switch on, for every session.
    """
    cfg = get_provider_config(openrouter.PROVIDER)
    client = ProviderHTTPClient(allowed_hosts=cfg.allowed_hosts, run_id=run_id)
    left = min(_limit(last_look) - booked_minor(client, run_id), minor_left(client, run_id))
    each = openrouter_picture_reserve_minor(  # as large as our questions get
        model=PICTURE_MODEL, input_chars=12_000, pictures=32, output_tokens=MAX_OUTPUT_TOKENS
    )
    return max(0, left // each)


def _limit(last_look: bool) -> int:
    return MOST_FOR_A_VIDEO - (0 if last_look else KEPT_FOR_THE_LAST_LOOK)


def _content(prompt: str, images: list[str]) -> list[dict[str, Any]]:
    """Each picture right behind its mark `[picture n]`, as in Test A; without marks at the end."""
    pictures: list[dict[str, Any]] = [
        {
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{image}", "detail": "high"},
        }
        for image in images
    ]
    pieces = re.split(r"(?m)^\[picture (\d+)\]$", prompt)
    marks = [int(number) for number in pieces[1::2]]
    if marks != list(range(1, len(images) + 1)):
        return [{"type": "text", "text": prompt}, *pictures]
    content: list[dict[str, Any]] = [{"type": "text", "text": pieces[0]}]
    for number, text in zip(marks, pieces[2::2], strict=True):
        content.append(pictures[number - 1])
        if text.strip():
            content.append({"type": "text", "text": text})
    return content


def ask(
    *,
    prompt: str,
    images: list[str],
    idempotency_key: str,
    run_id: str,
    transport: Any = None,
    last_look: bool = False,
) -> tuple[int, str]:
    """(status, text) of one question. An answer that is lost or cannot be paid is empty."""
    cfg = get_provider_config(openrouter.PROVIDER)
    client = ProviderHTTPClient(
        allowed_hosts=cfg.allowed_hosts, redirect_policy="deny", run_id=run_id, transport=transport
    )
    name = idempotency_key.split(":", 1)[0].removeprefix("picture_")[:12]
    hands = name == HANDS
    model, output = (
        (HAND_MODEL, _HAND_OUTPUT_TOKENS) if hands else (PICTURE_MODEL, MAX_OUTPUT_TOKENS)
    )
    # The model is part of the key: another one never meets this answer, or an old refusal.
    key = f"{_KEY}{name}:{sha256_hex(f'{model}:{idempotency_key}'.encode())[:40]}"
    reserve = openrouter_picture_reserve_minor(
        model=model,
        input_chars=len(prompt),
        pictures=len(images),
        output_tokens=output,
    )
    most = _limit(last_look)
    body = {
        "model": model,
        "provider": openrouter._routing(model),
        "max_tokens": output,
        "reasoning": {"effort": "low", "exclude": True},
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": _content(prompt, images)}],
    }
    url = f"{cfg.base_url.rstrip('/')}/chat/completions"
    try:
        with booking.held():  # nobody takes the money between this look and the reserve
            if booked_minor(client, run_id) + reserve > most:
                _logger.warning("picture_questions.money_used_up", question=name, most_minor=most)
                return 200, ""
            secret = resolve_secret(cfg.secret_env)
            call = openrouter._send(client, url, secret, body, key, reserve)
        if call.status >= 400:
            return call.status, ""
        payload = openrouter.checked_answer(call, model)
    except PipelineFailure as exc:
        if exc.failure_type not in (FailureType.UNKNOWN_OUTCOME, FailureType.FATAL):
            raise
        _logger.warning("picture_questions.answer_lost", question=name, error=exc.message)
        return 200, ""
    message = payload["choices"][0].get("message")
    text = message.get("content") if isinstance(message, dict) else None
    return call.status, text if isinstance(text, str) else ""
