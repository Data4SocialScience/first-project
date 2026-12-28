"""Every ElevenLabs profile speaks with the voice the owner chose, at a known price."""

from __future__ import annotations

from pathlib import Path

import pytest

from vp.adapters.external import resolve_voice_model
from vp.ledger.estimate import (
    ELEVENLABS_LIST_USD_PER_1000_CHARS,
    ELEVENLABS_RATE_PER_CHAR,
    estimate_run_cost,
)
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.targets import load_targets_document, resolve_targets

AMJID = "vH5LP38dcYJ3CIbC2rKX"
PROFILES = {
    path.stem: doc
    for path in sorted((Path(__file__).parents[1] / "config" / "profiles").glob("*.yaml"))
    if getattr((doc := load_stack_profile(path)).bindings.get("voice"), "adapter", "")
    == "elevenlabs_voice"
}


def test_the_production_profiles_are_covered() -> None:
    assert {"openai_elevenlabs_pixabay", "ollama_cloud_elevenlabs_pixabay"} <= set(PROFILES)


@pytest.mark.parametrize("name", PROFILES)
def test_the_profile_speaks_with_the_chosen_voice(name: str) -> None:
    voice = PROFILES[name].bindings["voice"]
    # Amjid is a professional voice, trained for the v4 models only.
    assert (voice.voice_id, voice.model) == (AMJID, "eleven_v4")
    assert resolve_voice_model(voice.model) == "eleven_v4"


def test_the_planned_speed_was_measured_with_the_chosen_voice() -> None:
    """A new voice needs a new measurement: the wrong speed stops a video after paying it."""
    doc = load_targets_document(Path(__file__).parents[1] / "config" / "targets.yaml")
    urdu = resolve_targets(doc, fmt="long_form").urdu_chars_per_second
    assert (AMJID, urdu) == ("vH5LP38dcYJ3CIbC2rKX", 13.5)


@pytest.mark.parametrize("name", PROFILES)
def test_the_voice_model_has_a_price_and_is_not_booked_below_it(name: str) -> None:
    model = PROFILES[name].bindings["voice"].model
    listed = ELEVENLABS_LIST_USD_PER_1000_CHARS[model]
    assert listed <= ELEVENLABS_RATE_PER_CHAR * 1000

    estimate = estimate_run_cost(
        run_id="voice", duration_s=60, language="ur", profile=PROFILES[name]
    )
    call = next(c for c in estimate.calls if c.capability.startswith("voice"))
    assert call.model == model
    assert call.rate_card_usd >= 960 * listed / 1000
