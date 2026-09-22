"""Task queues (brief §5.2).

At least four independently configurable queues/worker deployments. Cap
concurrency per queue and per adapter at the worker level.
"""

from __future__ import annotations

from enum import StrEnum


class Queue(StrEnum):
    API = "api"  # network-bound LLM, TTS, footage-generation, provider activities
    MEDIA_CPU = "media_cpu"  # FFmpeg, rendering, captions, audio, QC, local processing
    GPU = "gpu"  # local or reachable GPU inference
    DELIVERY = "delivery"  # external upload, publishing, post-publish verification


WORKFLOW_TASK_QUEUE = "vp-main"
