"""Ask one model to pick replacement stock subjects from tags real clips carry."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

from vp.visual_story import _stock_tokens

_ROLES = {"wide": "setting", "medium": "person or action", "close": "detail"}


@dataclass(frozen=True)
class GroundingAsk:
    scene_id: str
    sentence: str
    shot_size: str
    tried: tuple[str, ...]
    tags: tuple[str, ...]


def grounding_prompt(asks: Iterable[GroundingAsk]) -> str:
    lines = [
        "Choose replacement stock-footage subjects for video scenes. A stock library has real",
        "clips; the allowed tags for each scene are words those clips actually carry. Pick",
        "subjects a camera can film, built only from a scene's allowed tags, that show",
        "something its narration line talks about.",
        "",
        "Rules:",
        "- Give exactly 2 replacement subjects per scene, best first.",
        "- Each subject is 1-3 words.",
        "- Every word of a subject must come from that scene's allowed tags.",
        "- Never reuse a subject already tried for that scene.",
        "- Shot roles: wide = setting, medium = person or action, close = detail.",
        "- Describe something visible; avoid abstract concepts.",
        "- Reply with JSON only, no prose, in this shape:",
        '{"scenes":[{"scene_id":"...","subjects":["...","..."]}]}',
        "",
        "Scenes:",
    ]
    for ask in asks:
        role = _ROLES.get(ask.shot_size, "person or action")
        tried = ", ".join(ask.tried) if ask.tried else "(none)"
        tags = ", ".join(ask.tags) if ask.tags else "(none)"
        lines.extend(
            [
                f"scene_id: {ask.scene_id}",
                f"Narration line: {ask.sentence}",
                f"Shot role: {ask.shot_size} = {role}",
                f"Already tried (no footage): {tried}",
                f"Allowed tags: {tags}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _valid_subject(subject: object, allowed: set[str], tried: set[frozenset[str]]) -> str:
    if not isinstance(subject, str):
        return ""
    words = re.findall(r"[a-z0-9]+", subject.lower())
    if not 1 <= len(words) <= 3:
        return ""
    tokens = frozenset(_stock_tokens(subject))
    if not tokens or not tokens <= allowed or tokens in tried:
        return ""
    return " ".join(words)


def parse_grounding(text: str, asks: Iterable[GroundingAsk]) -> dict[str, tuple[str, ...]]:
    try:
        payload = json.loads(_strip_code_fence(text))
    except (TypeError, ValueError):
        return {}
    if not isinstance(payload, dict) or not isinstance(payload.get("scenes"), list):
        return {}
    by_id = {ask.scene_id: ask for ask in asks}
    parsed: dict[str, tuple[str, ...]] = {}
    for entry in payload["scenes"]:
        if not isinstance(entry, dict):
            continue
        scene_id = entry.get("scene_id")
        if not isinstance(scene_id, str):
            continue
        ask = by_id.get(scene_id)
        if ask is None or not isinstance(entry.get("subjects"), list):
            continue
        allowed = {tok for tag in ask.tags for tok in _stock_tokens(tag)}
        tried = {frozenset(_stock_tokens(subject)) for subject in ask.tried}
        kept: list[str] = []
        for item in entry["subjects"]:
            subject = _valid_subject(item, allowed, tried)
            if subject and subject not in kept:
                kept.append(subject)
        if kept:
            parsed[ask.scene_id] = tuple(kept)
    return parsed
