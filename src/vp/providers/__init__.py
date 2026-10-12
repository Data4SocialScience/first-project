"""Provider adapters package (§4, NF05, Task 5)."""

from __future__ import annotations

from typing import Any

from vp.providers.elevenlabs import ElevenLabsVoice
from vp.providers.ollama import (
    OllamaCloudEvidenceReview,
    OllamaCloudMetadata,
    OllamaCloudResearch,
    OllamaCloudScript,
    OllamaCloudScriptReview,
    OllamaCloudShotPlanner,
)
from vp.providers.openai import OpenAILLMResearch, OpenAILLMScript
from vp.providers.pixabay import PixabayStock

PROVIDER_ADAPTERS: dict[str, type[Any]] = {
    "ollama_cloud_research": OllamaCloudResearch,
    "ollama_cloud_evidence_review": OllamaCloudEvidenceReview,
    "ollama_cloud_script": OllamaCloudScript,
    "ollama_cloud_script_review": OllamaCloudScriptReview,
    "ollama_cloud_shot_planner": OllamaCloudShotPlanner,
    "ollama_cloud_metadata": OllamaCloudMetadata,
    "elevenlabs_voice": ElevenLabsVoice,
    "pixabay_stock": PixabayStock,
    "openai_research": OpenAILLMResearch,
    "openai_script": OpenAILLMScript,
}

__all__ = [
    "ElevenLabsVoice",
    "OllamaCloudEvidenceReview",
    "OllamaCloudMetadata",
    "OllamaCloudResearch",
    "OllamaCloudScript",
    "OllamaCloudScriptReview",
    "OllamaCloudShotPlanner",
    "OpenAILLMResearch",
    "OpenAILLMScript",
    "PROVIDER_ADAPTERS",
    "PixabayStock",
]

