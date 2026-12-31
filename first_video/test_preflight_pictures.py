"""uv run --directory E:/content-engine/work/platform pytest E:/content-engine/coordination/first_video/test_preflight_pictures.py"""

import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("preflight", Path(__file__).with_name("preflight.py"))
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)

LUNA = "openai/gpt-6-luna"


def models(*rows):
    return json.dumps({"data": [{"id": i, "architecture": {"input_modalities": m}} for i, m in rows]})


@pytest.mark.parametrize(
    ("body", "good"),
    [
        (models((LUNA, ["text", "image"])), True),
        (models((LUNA, ["text"])), False),
        (models(("openai/other", ["text", "image"])), False),
        (models(), False),
        (json.dumps({"data": [{"id": LUNA}]}), False),
        (json.dumps({"error": "x"}), False),
        ("not json", False),
        ("[]", False),
    ],
)
def test_only_a_model_the_key_may_show_pictures_to_passes(body, good):
    assert preflight.may_look_at_pictures(body, LUNA)[0] is good


@pytest.mark.parametrize(
    ("profile", "named"),
    [
        ({"picture_model": LUNA}, LUNA),
        ({"bindings": {"stock_broll": {"adapter": "pixabay_stock", "model": LUNA}}}, LUNA),
        ({"text_model": LUNA, "bindings": {"stock_broll": {"adapter": "pixabay_stock"}}}, ""),
        ({"text_model": LUNA}, ""),
        (None, ""),
    ],
)
def test_the_model_is_the_one_the_profile_names_for_pictures(profile, named):
    assert preflight.picture_model(profile) == named


@pytest.fixture
def seen(monkeypatch, tmp_path):
    """check_picture_model with a made-up profile and answer; returns what it called bad."""

    def run(profile_text, *, needed=("OPENROUTER_API_KEY",), status=200, body=None):
        folder = tmp_path / "config" / "profiles"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "s.yaml").write_text(profile_text, encoding="utf-8")
        said = {"ok": [], "bad": []}
        monkeypatch.setattr(preflight, "NEEDED_KEYS", needed)
        monkeypatch.setattr(preflight, "ok", lambda n, d: said["ok"].append(d))
        monkeypatch.setattr(preflight, "bad", lambda n, d: said["bad"].append(d))
        monkeypatch.setenv("OPENROUTER_API_KEY", "stand-in")
        answer = body if body is not None else models((LUNA, ["text", "image"]))
        monkeypatch.setattr(preflight, "_get", lambda url, headers=None: (status, answer.encode()))
        preflight.check_picture_model(tmp_path, "s")
        assert len(said["ok"]) + len(said["bad"]) == 1
        return bool(said["ok"]), (said["ok"] + said["bad"])[0]

    return run


def test_a_named_priced_and_allowed_model_passes(seen):
    assert seen(f"picture_model: {LUNA}\n")[0]


def test_a_profile_that_still_asks_ollama_is_stopped(seen):
    good, text = seen(f"picture_model: {LUNA}\n", needed=("OPENROUTER_API_KEY", "OLLAMA_API_KEY"))
    assert not good and "Ollama" in text
    assert not seen(f"text_model: {LUNA}\n")[0]


def test_no_price_a_refused_key_and_a_model_not_allowed_are_stopped(seen):
    assert not seen("picture_model: nobody/no-such-model\n")[0]
    assert not seen(f"picture_model: {LUNA}\n", status=401)[0]
    assert not seen(f"picture_model: {LUNA}\n", body=models(("a/b", ["image"])))[0]


@pytest.mark.parametrize(
    ("stages", "cents"),
    [
        (["research", "script"], preflight.AMOUNT_NEEDED_MINOR),
        (["research", "script", "shot_planning", "stock"], 35 + preflight.PICTURES_MINOR),
        (["script", "stock", "voice"], 35),
        (["script", "stock", "voice", "edit_planning"], 5),
    ],
)
def test_a_stopped_job_needs_only_what_is_still_to_come(tmp_path, stages, cents):
    rows = [{"stage": s, "calls": 1, "minor": 1} for s in stages]
    (tmp_path / "spend-stages.json").write_text(json.dumps({"stages": rows}), encoding="utf-8")
    assert preflight.amount_to_continue(tmp_path) == cents


def test_an_unknown_state_needs_the_whole_amount(tmp_path):
    assert preflight.amount_to_continue(tmp_path) == preflight.AMOUNT_NEEDED_MINOR
