"""A booked price is never below what is really paid, and there is one price.

Voice reported that `providers/http.py` held its own copy of the ElevenLabs
character price and rounded to the nearest cent, so a minute of Urdu narration
(about 950 characters, 28.5 cents) was booked at 28. The same fault was in the
GPU-seconds branch a few lines below. Both are settlement figures: they decide
what the shared spend record says a call really cost, so booking low makes the
day look cheaper than it was.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.ledger.estimate import ELEVENLABS_RATE_PER_CHAR, elevenlabs_minor
from vp.providers.http import _character_credit, extract_actual_usage_cost

HTTP_SOURCE = Path(__file__).resolve().parents[1] / "src" / "vp" / "providers" / "http.py"


class _Entry:
    """Just what the settlement reader looks at."""

    provider_id = "replicate"
    reserved_minor = 500
    estimated_minor = 500


def _answer(body: dict[str, Any], url: str = "https://api.replicate.com/v1/predictions") -> Any:
    return httpx.Response(
        200,
        json=body,
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", url),
    )


@pytest.mark.parametrize(
    ("characters", "cents"),
    [
        (0, 0),
        (1, 1),  # 0.03 cents, and a sent call is never free
        (10, 1),  # 0.3
        (101, 4),  # 3.03 — the old code booked 3
        (350, 11),  # 10.5 — the old code booked 10
        (950, 29),  # 28.5, about a minute of Urdu — the old code booked 28
    ],
)
def test_voice_characters_are_never_booked_below_their_price(characters: int, cents: int) -> None:
    booked, evidence = _character_credit(characters, "a test")
    assert booked == cents
    assert booked >= characters * ELEVENLABS_RATE_PER_CHAR * 100 - 1e-9
    assert f"characters={characters}" in evidence


def test_voice_characters_use_the_rate_card_itself() -> None:
    """Not a copy of the price: the same figure as the rate card, for every size."""
    for characters in (0, 1, 7, 99, 100, 101, 349, 350, 949, 950, 5000):
        assert _character_credit(characters, "a test")[0] == elevenlabs_minor(characters)


def test_the_paid_call_path_holds_no_second_copy_of_a_character_price() -> None:
    """The literal price must not come back into this file."""
    source = HTTP_SOURCE.read_text(encoding="utf-8")
    for copy in ("0.03", "0.00030", "0.0003 "):
        assert copy not in source, f"{copy} is a second copy of the voice price"


@pytest.mark.parametrize(
    ("gpu_seconds", "cents"),
    [
        (80.0, 5),  # 4.44 — the old code booked 4
        (0.5, 1),  # 0.02775, and a sent call is never free
        (100.0, 6),  # 5.55
        (1000.0, 56),  # 55.5 — the old code booked 56 here too, by luck
    ],
)
def test_gpu_seconds_are_never_booked_below_their_price(gpu_seconds: float, cents: int) -> None:
    booked, evidence = extract_actual_usage_cost(
        _answer({"gpu_seconds": gpu_seconds}), None, _Entry()
    )
    assert booked == cents
    assert booked >= gpu_seconds * 0.0555 - 1e-9
    assert f"gpu_seconds={gpu_seconds}" in evidence


def test_gpu_time_reported_as_predict_time_is_read_the_same_way() -> None:
    booked, evidence = extract_actual_usage_cost(
        _answer({"metrics": {"predict_time": 80.0}}), None, _Entry()
    )
    assert booked == 5
    assert "gpu_seconds=80.0" in evidence
