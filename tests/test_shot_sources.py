"""A planned visual source must be one the pipeline allowed."""

import pytest

from vp.pipeline import planned_visual_sources, visual_source_error


def test_a_source_outside_the_allowed_list_is_rejected() -> None:
    assert visual_source_error("avatar", ["stock"]) == (
        "Shot plan requested avatar, which is outside the allowed visual sources (stock)."
    )
    assert visual_source_error("stock", ["stock", "avatar"]) == ""
    assert visual_source_error("generated_image", None) == ""
    assert "unnamed source" in visual_source_error("", ["stock"])


@pytest.mark.parametrize("presenter", [None, False, "", "off", "Off", "false", "on"])
def test_avatar_is_allowed_only_for_photo_or_footage(presenter: object) -> None:
    assert planned_visual_sources(presenter, avatar_enabled=True) == ["stock"]
    assert planned_visual_sources(presenter, avatar_enabled=False) == ["stock"]


@pytest.mark.parametrize("presenter", ["photo", "footage", "Photo", "FOOTAGE"])
def test_photo_or_footage_adds_avatar_when_the_profile_allows_it(presenter: str) -> None:
    assert planned_visual_sources(presenter, avatar_enabled=True) == ["stock", "avatar"]
    assert planned_visual_sources(presenter, avatar_enabled=False) == ["stock"]
