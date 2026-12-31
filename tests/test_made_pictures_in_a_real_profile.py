"""The main profile must open with the made pictures in it, and still refuse every fixture."""

from __future__ import annotations

from pathlib import Path

import pytest

from vp.adapters.registry import AdapterRegistry
from vp.profiles.stack_profile import load_stack_profile, validate_profile

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "config" / "profiles" / "openai_elevenlabs_pixabay.yaml"


@pytest.fixture(scope="module")
def registry() -> AdapterRegistry:
    found = AdapterRegistry()
    found.discover_entry_points()
    return found


def test_the_main_profile_opens_with_made_pictures(registry: AdapterRegistry) -> None:
    bound = validate_profile(load_stack_profile(PROFILE), registry, production=True)
    assert bound["image_generation"]["adapter"] == "openrouter_pictures"
    assert bound["image_generation"]["not_used"] is False


def test_made_pictures_without_the_disclosure_are_refused(registry: AdapterRegistry) -> None:
    doc = load_stack_profile(PROFILE)
    # Without the speaking person, who would be refused first for the same reason.
    hidden = doc.model_copy(
        update={"synthetic_disclosure": False, "not_used": [*doc.not_used, "avatar"]}
    )
    with pytest.raises(ValueError, match="openrouter_pictures"):
        validate_profile(hidden, registry, production=True)


def test_a_fixture_in_its_place_is_still_refused(registry: AdapterRegistry) -> None:
    doc = load_stack_profile(PROFILE)
    fake = doc.bindings["image_generation"].model_copy(update={"adapter": "fake_image_gen"})
    changed = doc.model_copy(update={"bindings": {**doc.bindings, "image_generation": fake}})
    with pytest.raises(Exception, match="fake_image_gen"):
        validate_profile(changed, registry, production=True)
