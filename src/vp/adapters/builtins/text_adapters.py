"""Offline fake adapters (brief §5.5 `offline_fake`).

Zero network, zero paid calls. Every adapter produces REAL local media or
deterministic structured data so the offline end-to-end renders a genuinely
playable video. Each is honest about being fake: outputs are synthetic
fixtures, results are typed, determinism is declared where it holds.

Entry-point factories: each class exposes `manifest()` and accepts an
optional `AdapterRunContext` (media-writing) — the pipeline injects the real
context; contract tests may construct without one.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any

from vp.adapters.context import AdapterRunContext
from vp.adapters.manifest import AdapterManifest
from vp.contracts.base import Capability
from vp.hashing import sha256_hex

LIC_MIT = {"code": "MIT", "commercial_use_status": "cleared", "evidence_ref": "LICENSES.md"}


def _need_ctx(ctx: AdapterRunContext | None) -> AdapterRunContext:
    if ctx is None:
        raise RuntimeError("adapter requires a run context (pipeline execution)")
    return ctx


def _result(
    request: Any,
    ctx: AdapterRunContext | None,
    *,
    adapter_id: str,
    version: str,
    artifacts: list[dict[str, Any]] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    material = json.dumps(request.model_dump(mode="json"), sort_keys=True).encode("utf-8")
    out: dict[str, Any] = {
        "request_id": f"req_{sha256_hex(material)[:12]}",
        "adapter_id": adapter_id,
        "adapter_version": version,
        "artifacts": artifacts or [],
    }
    out.update(extra or {})
    return out


# --- text-stage adapters -------------------------------------------------------


class FakeResearch:
    adapter_id = "fake_research"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.RESEARCH,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            task_queue="api",
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        topic = getattr(request, "topic", "topic")
        first_excerpt = f"Offline fixture source for {topic}. This desk reports its own account."
        second_excerpt = f"A second desk reports a different fact about {topic}."
        payload = {
            "sources": [
                {
                    "url": "fixture://offline/source-1",
                    "identifier": "fixture-1",
                    "retrieved_at": "2026-09-21T00:00:00+00:00",
                    "title": f"Offline fixture source for {topic}",
                    "publisher": "alpha.example",
                    "content_sha256": sha256_hex(first_excerpt.encode()),
                    "publication_date": "2026-09-01",
                    "excerpt": first_excerpt,
                    "status": "verified",
                },
                {
                    "url": "fixture://desk.example/source-2",
                    "identifier": "fixture-2",
                    "retrieved_at": "2026-09-21T00:00:00+00:00",
                    "title": f"Second offline fixture source for {topic}",
                    "publisher": "desk.example",
                    "content_sha256": sha256_hex(second_excerpt.encode()),
                    "publication_date": "2026-09-02",
                    "excerpt": second_excerpt,
                    "status": "verified",
                },
            ],
            "untrusted_input": True,
        }
        data = json.dumps(payload, indent=2).encode("utf-8")
        art = ctx.write_artifact(
            data,
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request, ctx, adapter_id=self.adapter_id, version=self.version, artifacts=[art]
        )


class FakeEvidenceReview:
    adapter_id = "fake_evidence_review"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.EVIDENCE_REVIEW,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        sources = json.loads(ctx.read_bytes(request.sources_ref.artifact_id).decode("utf-8"))
        claim_map = [
            {
                "claim_id": "c1",
                "status": "not_applicable",
                "statement": "",
                "source_ids": [],
                "note": "fixture",
            }
        ]
        recorded = sources.get("sources") or []
        if os.environ.get("VP_EVIDENCE_FIXTURE") == "unsupported":
            claim_map = [
                {
                    "claim_id": "c-unsupported",
                    "status": "unsupported",
                    "statement": "The fixture claim has no source.",
                    "source_ids": [],
                    "note": "fixture unsupported",
                }
            ]
        elif recorded:
            first = recorded[0] if isinstance(recorded[0], dict) else {}
            claim_map[0]["status"] = "supported"
            claim_map[0]["statement"] = str(first.get("title") or "Offline fixture claim")
            claim_map[0]["source"] = str(first.get("title") or "")
            claim_map[0]["source_url"] = str(first.get("url") or "")
            claim_map[0]["source_ids"] = [str(first.get("identifier") or "fixture-1")]
            claim_map[0]["retrieval_date"] = str(first.get("retrieved_at") or "")
        payload = {"claim_map": claim_map, "unresolved_risks": [], "fixture": True}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.sources_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"claim_map": [dict(c) for c in claim_map], "unresolved_risks": []},
        )


class FakeBrief:
    adapter_id = "fake_brief"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.BRIEF_NORMALIZATION,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        raw = json.loads(ctx.read_bytes(request.raw_brief_ref.artifact_id).decode("utf-8"))
        brief = {
            "title": str(raw.get("topic", "untitled"))[:80],
            "language": raw.get("language", "en"),
            "format": raw.get("format", "long_form"),
            "target_duration_s": int(raw.get("target_duration_s", 20)),
            "style_profile": raw.get("style_profile", "fast_explainer"),
            "owner_inserts": list(raw.get("owner_inserts", [])),
            "strict_checks": raw.get("strict_checks", True),
        }
        if "topic_category" in raw:
            brief["topic_category"] = raw["topic_category"]
        if "representation_rules" in raw:
            brief["representation_rules"] = raw["representation_rules"]
        if "synthetic_disclosure" in raw:
            brief["synthetic_disclosure"] = raw["synthetic_disclosure"]
        if "time_sensitive" in raw:
            brief["time_sensitive"] = raw["time_sensitive"]
        if "audience_region" in raw:
            brief["audience_region"] = raw["audience_region"]
        for key in (
            "script_style",
            "speaking_style",
            "presenter",
            "offer_facts",
            "cta",
            "music_mood",
            "topic_en",
        ):
            if key in raw:
                brief[key] = raw[key]
        if "strict_checks" in raw:
            brief["strict_checks"] = bool(raw["strict_checks"])
        art = ctx.write_artifact(
            json.dumps(brief, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.raw_brief_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"brief": brief, "brief_ref": art},
        )


class BriefNormalizer(FakeBrief):
    adapter_id = "brief_normalizer"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.BRIEF_NORMALIZATION,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=False,
        )


class FakeScript:
    adapter_id = "fake_script"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.SCRIPT_WRITING,
            supported_contract_versions=("1",),
            deterministic=True,
            languages=("ur", "en"),
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        brief = json.loads(ctx.read_bytes(request.brief_ref.artifact_id).decode("utf-8"))
        topic = brief.get("topic") or brief.get("title", "topic")
        target_s = float(brief.get("target_duration_s", 10.0))
        target_words = int(target_s * 2.6)
        segments: list[dict[str, Any]]

        if brief.get("language") == "ur":
            ur_topic = topic
            if topic in ("the physics of paper planes", "topic", "untitled"):
                ur_topic = "کاغذی طیاروں کی فزکس"
            elif any(char.isascii() and char.isalpha() for char in str(topic)):
                # A Latin topic cannot be pasted into Urdu fixture speech.
                ur_topic = "اس موضوع"
            intro_text = f"آج ہم بات کریں گے {ur_topic} کے بارے میں۔"
            body_sentence = f"یہ {ur_topic} کی ایک دلچسپ مثال ہے۔ "
            outro_text = "شکریہ، ملنے کی امید۔"

            intro_w = len(intro_text.split())
            outro_w = len(outro_text.split())
            body_w = len(body_sentence.split())
            needed = max(1, target_words - intro_w - outro_w)
            reps = max(1, -(-needed // max(1, body_w)))
            body_text = " ".join((body_sentence * reps).split()[:needed])

            segments = [
                {"segment_id": "seg_intro_ur", "text": intro_text, "kind": "hook"},
                {"segment_id": "seg_body_ur", "text": body_text, "kind": "narration"},
                {"segment_id": "seg_outro_ur", "text": outro_text, "kind": "cta"},
            ]
        else:
            intro_text = f"Today we are talking about {topic}."
            body_sentence = f"Here is what makes {topic} interesting. "
            outro_text = "Thanks for watching — see you next time."

            intro_w = len(intro_text.split())
            outro_w = len(outro_text.split())
            body_w = len(body_sentence.split())
            needed = max(1, target_words - intro_w - outro_w)
            reps = max(1, -(-needed // max(1, body_w)))
            body_text = " ".join((body_sentence * reps).split()[:needed])

            segments = [
                {"segment_id": "seg_intro", "text": intro_text, "kind": "hook"},
                {"segment_id": "seg_body", "text": body_text, "kind": "narration"},
                {"segment_id": "seg_outro", "text": outro_text, "kind": "cta"},
            ]
        params = getattr(request, "params", None) or {}
        source_claims = (
            params.get("source_claims") if isinstance(params.get("source_claims"), list) else []
        )
        if source_claims:
            for index, segment in enumerate(segments):
                text = str(segment.get("text") or "").strip()
                if text.endswith("?") or text.endswith("؟"):
                    segment["is_opinion"] = True
                    continue
                claim = source_claims[min(index, len(source_claims) - 1)]
                segment["claim_id"] = str(claim.get("claim_id") or "")
                segment["source_ids"] = list(claim.get("source_ids") or [])
        max_chars = int(params.get("max_spoken_chars") or 0)
        if params.get("shorten_only") and max_chars > 0:
            total = sum(len(str(segment.get("text") or "")) for segment in segments)
            overflow = total - max_chars
            if overflow > 0:
                body = max(segments, key=lambda segment: len(str(segment.get("text") or "")))
                body_text_now = str(body.get("text") or "")
                keep = max(1, len(body_text_now) - overflow)
                body["text"] = body_text_now[:keep]
        payload = {
            "segments": segments,
            "language": brief.get("language", "en"),
            "source_claims": source_claims,
            "length_shortened": bool(params.get("shorten_only")),
        }
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.brief_ref.artifact_id,),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"segments": segments, "script_ref": art},
        )


class FakeScriptReview:
    adapter_id = "fake_script_review"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.SCRIPT_REVIEW,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        issues: list[str] = []
        if request.script_ref is not None:
            import re

            sc = json.loads(ctx.read_bytes(request.script_ref.artifact_id).decode("utf-8"))
            if sc.get("language") == "ur":
                for seg in sc.get("segments", []):
                    if re.search(r"[A-Za-z]", seg.get("text", "")):
                        issues.append(
                            f"script language mismatch: Urdu script segment {seg.get('segment_id')} contains Latin characters"
                        )
        if request.evidence_ref is not None:
            ev = json.loads(ctx.read_bytes(request.evidence_ref.artifact_id).decode("utf-8"))
            for entry in ev.get("claim_map", []):
                if entry.get("status") in ("unsupported", "conflicting"):
                    issues.append(
                        f"claim {entry['claim_id']} {entry['status']} — human review required"
                    )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            extra={"approved": not issues, "issues": issues},
        )


class FakeShotPlanner:
    adapter_id = "fake_shot_planner"
    version = "1.0.0"

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.SHOT_PLANNING,
            supported_contract_versions=("1",),
            deterministic=True,
            licences=LIC_MIT,  # type: ignore[arg-type]
            synthetic_output=True,
        )

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    def execute(self, request: Any) -> dict[str, Any]:
        ctx = _need_ctx(self.ctx)
        script = json.loads(ctx.read_bytes(request.script_ref.artifact_id).decode("utf-8"))
        brief = json.loads(ctx.read_bytes(request.brief_ref.artifact_id).decode("utf-8"))
        presenter = str(brief.get("presenter") or "off")
        allowed = request.params.get("allowed_visual_sources")
        if isinstance(allowed, list) and allowed:
            sources = [str(item) for item in allowed if str(item).strip()]
        elif presenter in {"photo", "footage"}:
            sources = ["stock", "avatar"]
        else:
            sources = ["stock"]
        if request.params.get("portrait_layout") == "presenter_top":
            sources = ["stock"]
        segments = script.get("segments", [])
        target_s = float(brief.get("target_duration_s", 20.0))
        target_shots = max(len(segments), max(1, int(math.ceil((target_s - 0.5) / 2.7))))
        title = brief.get("title") or brief.get("topic") or "explainer"
        clean_title = "".join(c for c in str(title) if ord(c) < 128).strip() or "explainer topic"
        scenes = []
        for i in range(target_shots):
            if i == 0 and segments:
                seg = segments[0]
            elif i == target_shots - 1 and len(segments) > 1:
                seg = segments[-1]
            elif len(segments) > 2:
                seg = segments[1]
            elif segments:
                seg = segments[min(i, len(segments) - 1)]
            else:
                seg = {"segment_id": "seg_main"}
            scenes.append(
                {
                    "scene_id": f"scene_{i + 1}",
                    "script_segment_ids": [seg["segment_id"]],
                    "visual_source": sources[i % len(sources)],
                    "visual_query": f"{clean_title} visual scene {i + 1}",
                    "reason": "offline rotation policy across available sources",
                    "continuity_group": "cg_main",
                }
            )
        payload = {"scenes": scenes, "format": brief.get("format", "long_form")}
        art = ctx.write_artifact(
            json.dumps(payload, indent=2).encode("utf-8"),
            media_type="application/json",
            parent_ids=(request.script_ref.artifact_id, request.brief_ref.artifact_id),
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return _result(
            request,
            ctx,
            adapter_id=self.adapter_id,
            version=self.version,
            artifacts=[art],
            extra={"scenes": scenes},
        )
