"""The one-prompt session can ask for the vertical cut (the first real video).

`_brief_yaml` wrote `render_short: false` for every long_form run, with no way
to ask otherwise: no owner-profile field, no sentence override. `vp run` honours
the field (cli.py defaults it to true), so the vertical version was simply never
made from this path, and the person was told "Vertical extra: off" whatever they
wanted. The owner asked for 16:9 *and* the vertical version for the first video.
"""

from __future__ import annotations

import yaml

from vp.session_driver import _brief_yaml, _confirm_text, _resolve

BASE = {
    "language": "ur",
    "format": "long_form",
    "target_duration_s": 60,
    "stack_profile": "ollama_cloud_elevenlabs_pixabay",
    "script_style": "news",
    "style": "task15_news",
    "presenter": "off",
    "approver": "Test Person",
}
TOPIC = "bijli ki qeemat is hafte barh gai"


def _brief(**extra: object) -> dict[str, object]:
    resolved, error = _resolve(TOPIC, {**BASE, **extra})
    assert resolved is not None, error
    return dict(yaml.safe_load(_brief_yaml(resolved, TOPIC)))


def test_the_owner_can_ask_for_the_vertical_version() -> None:
    assert _brief(vertical_version=True)["render_short"] is True


def test_the_briefs_own_name_works_too() -> None:
    """`render_short` is what the brief and `vp run` call it."""
    assert _brief(render_short=True)["render_short"] is True


def test_nothing_changes_for_a_profile_that_does_not_ask() -> None:
    assert _brief()["render_short"] is False
    assert _brief(vertical_version=False)["render_short"] is False


def test_a_shorts_run_is_vertical_already() -> None:
    """No `render_short` at all for shorts: there is nothing to cut again."""
    assert "render_short" not in _brief(format="shorts", vertical_version=True)


def test_the_person_is_told_which_one_they_are_getting() -> None:
    def shown(**extra: object) -> str:
        resolved, error = _resolve(TOPIC, {**BASE, **extra})
        assert resolved is not None, error
        return _confirm_text(resolved, TOPIC, 100, "allow_listed", "ollama_cloud", "gemma4:31b")

    assert "Vertical extra: yes, a 9:16 cut as well" in shown(vertical_version=True)
    assert "Vertical extra: off" in shown()
    assert "Vertical extra" not in shown(format="shorts")


def test_the_example_profile_documents_the_field() -> None:
    """The example is the only documentation the owner reads."""
    from pathlib import Path

    example = Path(__file__).resolve().parents[1] / "config" / "owner_profile.example.yaml"
    text = example.read_text(encoding="utf-8")
    assert "vertical_version" in text
    assert yaml.safe_load(text)["vertical_version"] is False
