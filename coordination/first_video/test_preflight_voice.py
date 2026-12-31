"""The voice check passes only when this key can really speak with the profile's voice.

    uv run --directory E:/content-engine/work/platform pytest E:/content-engine/coordination/first_video

No request leaves the computer: the answers are made up here, in the form
ElevenLabs gave on 28 December.
"""

import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import preflight

V = preflight.VOICE_ID
FREE = {"tier": "free", "status": "free", "character_count": 0, "character_limit": 10000}
PAID = {"tier": "starter", "status": "active", "character_count": 0, "character_limit": 30000}
LIBRARY = {"voice_id": V, "name": "L", "category": "professional", "is_owner": False}
PREMADE = {"voice_id": V, "name": "P", "category": "premade", "is_owner": False}
OWN = {"voice_id": V, "name": "O", "category": "cloned", "is_owner": True}
MODELS = [{"model_id": "eleven_v3", "can_do_text_to_speech": True}]
NOT_FOUND = {"detail": {"code": "voice_not_found"}}


def run(monkeypatch, voice, plan, models=(200, MODELS)):
    answers = {"/v1/user/subscription": plan, f"/v1/voices/{V}": voice, "/v1/models": models}

    def get(url, headers):
        status, body = answers[url.removeprefix("https://api.elevenlabs.io")]
        return status, json.dumps(body).encode()

    monkeypatch.setenv("ELEVENLABS_API_KEY", "stand-in")
    monkeypatch.setattr(preflight, "_get", get)
    monkeypatch.setattr(preflight, "_bad", [])
    preflight.check_voice()
    return preflight._bad


@pytest.mark.parametrize(
    ("voice", "plan"),
    [
        ((200, LIBRARY), (200, PAID)),
        ((200, PREMADE), (200, FREE)),
        ((200, OWN), (200, FREE)),
        ((200, PREMADE), (401, None)),  # a key that may not read the plan
    ],
)
def test_a_voice_this_key_can_use_passes(monkeypatch, voice, plan):
    assert run(monkeypatch, voice, plan) == []


@pytest.mark.parametrize(
    ("voice", "plan", "models"),
    [
        ((400, NOT_FOUND), (200, FREE), (200, MODELS)),  # the account of 28 December
        ((400, NOT_FOUND), (200, PAID), (200, MODELS)),
        ((404, NOT_FOUND), (200, PAID), (200, MODELS)),
        ((200, LIBRARY), (200, FREE), (200, MODELS)),  # found, and still not allowed
        ((200, {"voice_id": V}), (200, FREE), (200, MODELS)),  # says nothing about itself
        ((200, LIBRARY), (401, None), (200, MODELS)),
        ((200, LIBRARY), (200, {**PAID, "status": "past_due"}), (200, MODELS)),
        ((200, LIBRARY), (200, PAID), (200, [])),
        ((200, LIBRARY), (200, PAID), (500, None)),
        ((401, None), (401, None), (401, None)),
        ((500, None), (200, PAID), (200, MODELS)),
        ((200, None), (200, PAID), (200, MODELS)),
        ((200, LIBRARY), (200, {**PAID, "character_count": 29000}), (200, MODELS)),
    ],
)
def test_anything_else_stops_the_start(monkeypatch, voice, plan, models):
    assert run(monkeypatch, voice, plan, models) != []


def test_the_model_checked_is_the_one_the_profile_names(monkeypatch):
    """Main moved to another model on 28 December and the check went on asking for the old one."""
    monkeypatch.setattr(preflight, "VOICE_MODEL", "eleven_v9")
    assert run(monkeypatch, (200, LIBRARY), (200, PAID)) != []


def test_a_face_finder_that_cannot_work_stops_the_start(monkeypatch):
    """The video would be finished without it, with faces cut off, and nobody would notice."""
    people = types.ModuleType("vp.media.people")
    monkeypatch.setitem(sys.modules, "vp.media.people", people)
    monkeypatch.setattr("vp.media.people", people, raising=False)
    monkeypatch.setattr(preflight, "_bad", [])
    people.check_ready = lambda: None
    preflight.check_face_finder()
    assert preflight._bad == []

    def broken():
        raise RuntimeError("OpenCV is not installed")

    people.check_ready = broken
    preflight.check_face_finder()
    assert preflight._bad == ["face finder"]
