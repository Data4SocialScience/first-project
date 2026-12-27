"""The cost shown for a video uses the same prices as the spend record.

Two figures were each their own price, so what the owner was shown disagreed
with what the day's total said:

* `providers/openai.py` used `max(round(total_tokens * 0.002), 1)` — a flat
  2 cents per 1,000 tokens whatever the model, and blind to the difference
  between input and output. For gpt-4o that is about five times the real price.
* `adapters/external.py` used `round(total_chars * 0.03)` — a third copy of the
  voice price, rounded to the nearest cent, so it showed less than was paid.

Both now come from the rate card in `ledger/estimate.py`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vp.ledger.estimate import (
    ELEVENLABS_RATE_PER_CHAR,
    UnknownPrice,
    elevenlabs_minor,
    openai_reserve_minor,
    openai_token_minor,
)
from vp.providers.openai import _reported_token_cost

SRC = Path(__file__).resolve().parents[1] / "src" / "vp"


def _usage(prompt: int, completion: int) -> dict[str, int]:
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
    }


def _the_old_flat_figure(prompt: int, completion: int) -> int:
    return max(round((prompt + completion) * 0.002), 1)


@pytest.mark.parametrize(
    ("prompt", "completion", "cents"),
    [
        (100, 50, 1),  # 0.075c, and a sent call is never free
        (10_000, 2_000, 5),  # 4.5c — the flat figure showed 24
        (12_000, 0, 3),  # 3.0c, all input — the flat figure showed 24
        (0, 12_000, 12),  # 12.0c, all output — the flat figure showed 24
    ],
)
def test_openai_tokens_are_shown_at_the_rate_card_price(
    prompt: int, completion: int, cents: int
) -> None:
    cost = _reported_token_cost("gpt-4o", _usage(prompt, completion))
    assert cost.amount_minor == cents
    assert cost.amount_minor == openai_token_minor("gpt-4o", prompt, completion)
    assert cost.billing_unit == "token"
    assert f"prompt_tokens={prompt}" in cost.evidence
    assert f"completion_tokens={completion}" in cost.evidence


def test_the_shown_cost_tells_input_and_output_apart() -> None:
    """The flat figure could not: the same tokens cost four times as much as output."""
    same_total = 12_000
    all_input = _reported_token_cost("gpt-4o", _usage(same_total, 0)).amount_minor
    all_output = _reported_token_cost("gpt-4o", _usage(0, same_total)).amount_minor
    assert all_input < all_output
    assert _the_old_flat_figure(same_total, 0) == _the_old_flat_figure(0, same_total)


def test_the_shown_cost_tells_the_models_apart() -> None:
    """The flat figure could not: gpt-4o-mini is far cheaper than gpt-4o."""
    usage = _usage(200_000, 50_000)
    big = _reported_token_cost("gpt-4o", usage).amount_minor
    small = _reported_token_cost("gpt-4o-mini", usage).amount_minor
    assert small < big


def test_a_model_with_no_price_is_refused_before_the_call_not_guessed() -> None:
    """Why `_reported_token_cost` need not handle an unknown price.

    Both the reserve and the settle read the same table, so a model the rate
    card does not price cannot be sent at all: `_call_openai_chat` turns this
    into a POLICY_BLOCKED failure before the request leaves. The end-to-end
    proof is in tests/test_r5_03_authentication_formats.py.
    """
    with pytest.raises(UnknownPrice):
        openai_reserve_minor(model="gpt-nonexistent", input_chars=100, search_calls=0)
    with pytest.raises(UnknownPrice):
        openai_token_minor("gpt-nonexistent", 100, 50)


@pytest.mark.parametrize(
    ("characters", "cents"),
    [
        (0, 0),
        (350, 11),  # 10.5c — the copy showed 10
        (950, 29),  # 28.5c, about a minute of Urdu — the copy showed 28
    ],
)
def test_voice_characters_are_shown_at_the_rate_card_price(characters: int, cents: int) -> None:
    assert elevenlabs_minor(characters) == cents
    assert elevenlabs_minor(characters) >= characters * ELEVENLABS_RATE_PER_CHAR * 100 - 1e-9


@pytest.mark.parametrize(
    ("where", "copy"),
    [
        ("providers/openai.py", "0.002"),
        ("adapters/external.py", "0.03"),
        ("providers/http.py", "0.03"),
    ],
)
def test_no_file_holds_its_own_copy_of_a_price(where: str, copy: str) -> None:
    source = (SRC / where).read_text(encoding="utf-8")
    assert copy not in source, f"{where} holds its own copy of a price ({copy})"
