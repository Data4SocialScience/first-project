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
        payload = {
            "sources": [
                {
                    "url": "fixture://offline/source-1",
                    "identifier": "fixture-1",
                    "retrieved_at": "2026-09-21T00:00:00+00:00",
                    "title": f"Offline fixture source for {topic}",
                    "publisher": "vp-fixture",
                    "content_sha256": sha256_hex(topic.encode()),
                    "status": "synthetic_fixture",
                }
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
            {"claim_id": "c1", "status": "not_applicable", "source_ids": [], "note": "fixture"}
        ]
        if sources.get("sources"):
            claim_map[0]["status"] = "supported"
            claim_map[0]["source_ids"] = ["fixture-1"]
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
    version = "1.0.1"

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
        if "strict_checks" in raw:
            brief["strict_checks"] = bool(raw["strict_checks"])
        if "stock_search_queries" in raw:
            brief["stock_search_queries"] = list(raw["stock_search_queries"])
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
    version = "1.0.1"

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

        if brief.get("language") == "ur":
            ur_topic = topic
            if topic in ("the physics of paper planes", "topic", "untitled"):
                ur_topic = "کاغذی طیاروں کی فزکس"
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
        payload = {"segments": segments, "language": brief.get("language", "en")}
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
        strict_checks = getattr(request, "strict_checks", True)
        if request.evidence_ref is not None and strict_checks:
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
    version = "1.0.5"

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
        # Cutaways: presenter ↔ stock only. Do not schedule generated_image
        # placeholders when stock can fill the timeline (reuse allowed upstream).
        sources = ["avatar", "stock"]
        if request.params.get("portrait_layout") == "presenter_top":
            sources = ["stock"]
        segments = script.get("segments", [])
        target_s = float(brief.get("target_duration_s", 20.0))
        # Prefer style pacing so calm/teaching profiles do not inherit the
        # old ~2.7s micro-cut density from fast_explainer.
        pacing = request.params.get("pacing") if isinstance(request.params, dict) else None
        pacing = pacing if isinstance(pacing, dict) else {}
        max_shot_s = float(pacing.get("max_shot_s") or 2.7)
        min_shot_s = float(pacing.get("min_shot_s") or 1.0)
        span_s = max((min_shot_s + max_shot_s) / 2.0, 1.0)
        target_shots = max(len(segments), max(1, math.ceil((target_s - 0.5) / span_s)))
        title = brief.get("title") or brief.get("topic") or "explainer"
        clean_title = "".join(c for c in str(title) if ord(c) < 128).strip() or "explainer topic"
        # Optional owner English Pixabay queries (aligned to narration beats).
        raw_queries = brief.get("stock_search_queries") or []
        stock_queries = [
            str(q).strip()
            for q in raw_queries
            if isinstance(q, str) and str(q).strip() and all(ord(c) < 128 for c in str(q))
        ]
        from vp.profiles.style_profile import ce_cut_policy_enabled

        params = request.params if isinstance(request.params, dict) else {}
        cut_policy = params.get("ce_cut_policy") if ce_cut_policy_enabled() else None
        # Lab default (flag off): keep open B-roll run. Flag on may select alternate.
        pattern = "open_broll_run_close"
        min_streak = 2
        if isinstance(cut_policy, dict):
            pattern = str(cut_policy.get("presenter_block_pattern") or pattern)
            min_streak = int(cut_policy.get("min_broll_streak") or 2)

        if sources == ["stock"]:
            source_order = ["stock"] * target_shots
            pattern = "stock_only"
        elif pattern == "alternate":
            source_order = [sources[i % len(sources)] for i in range(target_shots)]
        elif target_shots == 1:
            source_order = ["avatar"]
            pattern = "open_broll_run_close"
        elif target_shots == 2:
            source_order = ["avatar", "stock"]
            pattern = "open_broll_run_close"
        else:
            n_stock = max(min_streak, target_shots - 2)
            n_stock = min(n_stock, target_shots - 2)
            source_order = ["avatar"] + ["stock"] * n_stock + ["avatar"]
            if len(source_order) > target_shots:
                source_order = [*source_order[: target_shots - 1], "avatar"]
            while len(source_order) < target_shots:
                source_order.insert(-1, "stock")
            pattern = "open_broll_run_close"

        scenes = []
        stock_query_idx = 0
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
            source = source_order[i]
            if source == "stock" and stock_queries:
                visual_query = stock_queries[stock_query_idx % len(stock_queries)]
                stock_query_idx += 1
                reason = "owner stock_search_queries in a consecutive B-roll run"
            elif source == "stock":
                visual_query = f"{clean_title} visual scene {i + 1}"
                reason = "stock run without owner queries"
            else:
                visual_query = f"{clean_title} visual scene {i + 1}"
                reason = "presenter open/close around stock run"
            scenes.append(
                {
                    "scene_id": f"scene_{i + 1}",
                    "script_segment_ids": [seg["segment_id"]],
                    "visual_source": source,
                    "visual_query": visual_query,
                    "reason": reason,
                    "continuity_group": "cg_main",
                }
            )
        payload = {
            "scenes": scenes,
            "format": brief.get("format", "long_form"),
            "shot_sequence_pattern": pattern,
        }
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
