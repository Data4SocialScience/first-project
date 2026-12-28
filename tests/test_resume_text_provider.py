"""A live resume keeps the text provider its job was created with.

Without this the first API key found decides the provider, so a gpt-4o job
could silently resume on Ollama under a different model.
"""

from __future__ import annotations

import os

import pytest

from vp.cli import _apply_job_text_profile


@pytest.fixture
def clean_provider_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VP_M1_PROVIDER", raising=False)
    monkeypatch.delenv("VP_M1_MODEL", raising=False)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    yield
    os.environ.pop("VP_M1_PROVIDER", None)
    os.environ.pop("VP_M1_MODEL", None)


def test_resume_takes_the_provider_from_the_job_profile(clean_provider_env) -> None:
    _apply_job_text_profile("openai_elevenlabs_pixabay")
    assert os.environ["VP_M1_PROVIDER"] == "openrouter"
    assert os.environ["VP_M1_MODEL"] == "openai/gpt-6-luna"


def test_an_explicit_provider_is_not_overridden(clean_provider_env, monkeypatch) -> None:
    monkeypatch.setenv("VP_M1_PROVIDER", "gemini")
    _apply_job_text_profile("openai_elevenlabs_pixabay")
    assert os.environ["VP_M1_PROVIDER"] == "gemini"
    assert "VP_M1_MODEL" not in os.environ


def test_an_unknown_profile_leaves_the_environment_alone(clean_provider_env) -> None:
    _apply_job_text_profile("not_a_registered_profile")
    assert "VP_M1_PROVIDER" not in os.environ
    assert "VP_M1_MODEL" not in os.environ


def test_an_offline_profile_sets_no_paid_provider(clean_provider_env) -> None:
    _apply_job_text_profile("offline_fake")
    assert "VP_M1_PROVIDER" not in os.environ


def test_a_denied_network_policy_sets_no_provider(clean_provider_env, monkeypatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    _apply_job_text_profile("openai_elevenlabs_pixabay")
    assert "VP_M1_PROVIDER" not in os.environ
