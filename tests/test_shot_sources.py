"""A planned visual source must be one the pipeline allowed."""

from vp.pipeline import visual_source_error


def test_a_source_outside_the_allowed_list_is_rejected() -> None:
    assert visual_source_error("avatar", ["stock"]) == (
        "Shot plan requested avatar, which is outside the allowed visual sources (stock)."
    )
    assert visual_source_error("stock", ["stock", "avatar"]) == ""
    assert visual_source_error("generated_image", None) == ""
    assert "unnamed source" in visual_source_error("", ["stock"])
