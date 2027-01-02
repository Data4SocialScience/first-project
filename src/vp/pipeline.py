"""The complete offline product workflow (brief §2.1, M2 acceptance).

Runs the full production sequence on the `offline_fake` profile with real
local media artifacts, real stage records, hash-bound CLI approvals, ledger
entries (zero-cost: no provider is paid), cache behaviour and QC — producing
playable proxy and master files that include owner photo + clip inserts at
their anchors. No network, no paid calls, no owner media required.
"""

from __future__ import annotations

import contextlib
import json
import math
import re
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vp.adapters.registry import AdapterRegistry
from vp.approvals import (
    AUTOMATIC_TEST,
    LEAD_FINAL,
    POLICY_CHECK,
    ApprovalError,
    create_approval,
    decide,
    latest,
    owner_approved,
    require_approved,
    require_owner_approvals_for_publish,
)
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import (
    AvatarRequest,
    AvatarResult,
    BriefNormalizationRequest,
    BriefNormalizationResult,
    CaptionsRequest,
    CaptionsResult,
    EditPlanningRequest,
    EditPlanningResult,
    EvidenceReviewRequest,
    EvidenceReviewResult,
    ImageGenerationRequest,
    ImageGenerationResult,
    Lang,
    MetadataRequest,
    MetadataResult,
    MusicRequest,
    MusicResult,
    PublishRequest,
    PublishResult,
    QCRequest,
    QCResult,
    ReframingRequest,
    ReframingResult,
    RenderRequest,
    RenderResult,
    ResearchRequest,
    ResearchResult,
    ScriptReviewRequest,
    ScriptReviewResult,
    ScriptWritingRequest,
    ScriptWritingResult,
    SfxRequest,
    SfxResult,
    ShotPlanningRequest,
    ShotPlanningResult,
    StockSearchRequest,
    StockSearchResult,
    TimelineBuildingRequest,
    TimelineBuildingResult,
    VideoGenerationRequest,
    VideoGenerationResult,
    VoiceRequest,
    VoiceResult,
)
from vp.db.models import Approval, Job, TimelineVersionRow
from vp.domain.timeline import Timeline
from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash, sha256_hex
from vp.ids import TENANT_ID, new_id
from vp.ledger.service import LedgerService
from vp.media.ffmpeg import FFmpegError, ffprobe
from vp.media.graphics import (
    CAPTION_TEMPLATES,
    GraphicsError,
    find_browser,
    require_caption_browser,
)
from vp.media.rhythm import timeline_rhythm
from vp.media.voice_check import calm_end_s
from vp.observability import bind_correlation_id, get_logger
from vp.profiles.stack_profile import (
    StackProfileDocument,
    load_stack_profile,
    stack_profile_hash,
    validate_profile,
)
from vp.profiles.style_profile import StyleProfile, style_profile_hash
from vp.profiles.targets import (
    TargetsDocument,
    load_targets_document,
    resolve_targets,
    targets_hash,
)
from vp.providers import coverr
from vp.providers.pixabay import picture_direction_on
from vp.recipes import OWN_WORDS_LEAST, pacing_problem, planned_share
from vp.script_repair import (
    IMPROVE_ROUNDS,
    improvement_note,
    keep_what_passed,
    refused_sentences,
    search_queries,
    spoken_length,
    useful_sources,
    without_refused,
)
from vp.script_styles import load_script_style_guide
from vp.scripting.adapters import (
    EVIDENCE,
    GAPS,
    PLAN,
    SCRIPT,
    SCRIPT_STAGE_ADAPTERS,
    new_stage_is_on,
    refuse_another_way,
    storyteller,
)
from vp.scripting.ready import LEAD, beyond_style, lead_final, ready_script
from vp.stages import StageContext, StageRunner, _emit
from vp.storage import ArtifactStore, ObjectStore
from vp.unused_ideas import texts_left_out, unused_ideas
from vp.visuals import shown
from vp.visuals.last_look import shots_on_screen
from vp.voice import listen
from vp.writing_marks import without_marks

_logger = get_logger("vp.pipeline")


def _as_ref(data: dict[str, Any]) -> ArtifactRef:
    return ArtifactRef.model_validate(data)


def _first_ref(store: Any, result: Any) -> ArtifactRef:
    return _as_ref(store.ref_dict(result.artifacts[0].artifact_id))


_STOCK_CLIP_FIELDS = (
    "provider_clip_id",
    "media_kind",
    "actual_shot_size",
    "visual_score",
    "source_page_url",
    "provider",
    "subject",
    "context",
    "sentence",
    "requested_shot_size",
    "grade",
    "grounded_from",
    "keep",
)


def _stock_clip_dict(ref: ArtifactRef, candidate: Any) -> dict[str, Any]:
    d = ref.model_dump(mode="json")
    if candidate is None:
        return d
    cand_q = getattr(candidate, "query", None)
    if cand_q:
        d["query"] = cand_q
    cand_scene = getattr(candidate, "scene_id", None)
    if cand_scene:
        d["scene_id"] = cand_scene
    d.update({key: getattr(candidate, key, None) for key in _STOCK_CLIP_FIELDS})
    return d


def _stock_stage_identity() -> dict[str, bool]:
    from vp.providers import pixabay as pixabay_mod

    identity = {"pexels_enabled": bool(pixabay_mod.pexels_api_key())}
    if coverr.coverr_api_key():
        identity["coverr_enabled"] = True
    return identity


def _video_about(brief: dict[str, Any]) -> dict[str, dict[str, str]]:
    """The topic and the viewers' region for the picture step; nothing when the brief has none."""
    named = {"topic": brief.get("topic"), "audience": brief.get("audience_region")}
    about = {
        name: " ".join(value.split()) for name, value in named.items() if isinstance(value, str)
    }
    about = {name: value for name, value in about.items() if value}
    return {"video_about": about} if about else {}


def _first_picture(script: dict[str, Any]) -> dict[str, str]:
    """What the writer wants to see first, chosen together with the opening line."""
    wish = script.get("first_picture")
    wish = " ".join(wish.split())[:300] if isinstance(wish, str) else ""
    return {"first_picture": wish} if wish else {}


def _next_timeline_revision(session: Session, job_id: str) -> tuple[int, int | None]:
    previous = (
        session.execute(
            select(TimelineVersionRow.version)
            .where(TimelineVersionRow.job_id == job_id)
            .order_by(TimelineVersionRow.version.desc())
        )
        .scalars()
        .first()
    )
    return (previous + 1, previous) if previous is not None else (1, None)


def _release_fixture_entry(ledger: LedgerService, entry: Any) -> Any:
    if (
        entry.provider_id not in ("fixture_voice", "fixture_stock", "fixture_gen")
        or entry.estimated_minor != 0
    ):
        raise ValueError("Only zero-cost fixture entries may be reused here")
    if entry.state == "RELEASED":
        return entry
    ledger.reserve(entry.id)
    return ledger.release(entry.id)


def pair_repaired_segments(
    before: list[dict[str, Any]], after: list[dict[str, Any]]
) -> list[dict[str, str]]:
    """Pair revisions by durable segment ID, not incidental list position."""
    revised = {str(seg.get("segment_id")): str(seg.get("text", "")) for seg in after}
    changes = []
    for seg in before:
        segment_id = str(seg.get("segment_id"))
        original = str(seg.get("text", ""))
        updated = revised.get(segment_id, "(removed)")
        if original != updated:
            changes.append({"before": original, "after": updated})
    return changes


# Characters of each saved page that the writer reads. The first 2,000 of a long page were
# often only its introduction.
_WRITER_READS = 5_000


def _refused(result: Any) -> list[Any]:
    """The claims this fact check did not accept."""
    return [
        claim
        for claim in getattr(result, "claim_map", ()) or ()
        if str(getattr(claim.status, "value", claim.status)).lower()
        in ("unsupported", "conflicting")
    ]


@dataclass
class _CheckedScript:
    """A rewritten script after the fact check, without the sentences it refused."""

    ref: ArtifactRef
    result: Any
    segments: list[dict[str, Any]]
    dropped: list[str]
    left: list[Any]  # refused again in the last check: this script must not be used


@dataclass
class PipelinePaths:
    work_dir: Path
    font_dir: Path | None = None
    outputs_dir: Path | None = None


@dataclass
class PipelineReport:
    job_id: str
    status: str = "running"
    format: str = "long_form"
    language: str = "en"
    errors: list[str] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)
    timeline_hash: str = ""
    outputs: dict[str, str] = field(default_factory=dict)
    qc: dict[str, Any] = field(default_factory=dict)
    approvals: dict[str, str] = field(default_factory=dict)
    ledger_entries: int = 0
    cache_hits: int = 0
    metrics: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps({k: v for k, v in self.__dict__.items()}, indent=2, ensure_ascii=False)


# A new video must not open like one of the client's last approved videos.
RECENT_VIDEOS = 3
MUSIC_MOODS = {"news": "serious", "explainer": "calm", "marketing": "upbeat"}
_OPENING_LOOKS = ("hook_pop", "hook_slam", "hook_band", "hook_rise")
_AVATAR_PRESENTERS = frozenset({"photo", "footage"})
# These never read `allowed_visual_sources`: every scene they plan is stock footage.
# Take a planner off this list in the change that teaches it to plan the person.
STOCK_ONLY_PLANNERS = frozenset({"ollama_cloud_shot_planner", "example_llm_shot_planner"})


def presenter_asked_for(brief: dict[str, Any]) -> bool:
    """A photo or footage presenter, or lip-sync settings, which only serve one."""
    text = str(brief.get("presenter") or "").strip().lower()
    return text in _AVATAR_PRESENTERS or bool(brief.get("lipsync"))


def split_screen_shows_the_person(style: StyleProfile, fmt: str, render_shorts: bool) -> bool:
    """Split screen is built only into the extra vertical video of a long-form job.

    The master stays the stock edit, so a short, or a job without the vertical video,
    would be finished without the person.
    """
    return style.portrait_layout == "presenter_top" and fmt == "long_form" and render_shorts


def _presenter_lost(why: str) -> PipelineFailure:
    return PipelineFailure(
        FailureType.USER_INPUT,
        f"A presenter was asked for, but {why}. The video would be made without the person, "
        "so it was stopped here. Start a new job with presenter off. The split-screen style "
        "portrait_presenter_top shows the person only in the extra vertical video of a "
        "long-form job, on a profile that has a presenter.",
    )


def planned_visual_sources(presenter: object, *, avatar_enabled: bool) -> list[str]:
    """Stock, plus avatar only for an explicit photo or footage presenter."""
    text = presenter.strip().lower() if isinstance(presenter, str) else ""
    sources = ["stock"]
    if text in _AVATAR_PRESENTERS and avatar_enabled:
        sources.append("avatar")
    return sources


def visual_source_error(source: object, allowed: object) -> str:
    """Reject a planned source that sits outside the list sent to the planner."""
    if not isinstance(allowed, list):
        return ""
    allowed_set = {str(item).strip() for item in allowed if str(item).strip()}
    if not allowed_set:
        return ""
    name = str(source or "").strip()
    if name in allowed_set:
        return ""
    shown = name or "an unnamed source"
    listed = ", ".join(sorted(allowed_set))
    return f"Shot plan requested {shown}, which is outside the allowed visual sources ({listed})."


def clip_ids_in_timeline(payload: dict[str, Any]) -> list[str]:
    """Pixabay ids already placed on a preview. A picture retry leaves these out."""
    found: list[str] = []
    for clip in payload.get("video_clips") or []:
        if not isinstance(clip, dict):
            continue
        intent = clip.get("visual_intent") or {}
        clip_id = intent.get("provider_clip_id")
        if clip_id:
            found.append(str(clip_id))
    return list(dict.fromkeys(found))


class OfflinePipeline:
    """One top-level orchestration of the offline workflow.

    The Temporal workflow (§5.2) remains the production orchestrator; this
    module executes the same stage contracts through the same StageRunner,
    store and approvals — used by the CLI demo, tests and the M2 gate. Media
    bytes never cross a workflow boundary: everything here is artifact refs.
    """

    def __init__(
        self,
        session: Session,
        registry: AdapterRegistry,
        objects: ObjectStore,
        paths: PipelinePaths,
    ) -> None:
        self.session = session
        self.registry = registry
        self.store = ArtifactStore(session, objects)
        self.runner = StageRunner(registry, self.store)
        self.paths = paths
        self._current_stage = "unknown"

    # -- public entry ---------------------------------------------------------

    def run(
        self,
        *,
        brief: dict[str, Any],
        owner_inserts: list[dict[str, Any]],
        style: StyleProfile,
        tenant_id: str = TENANT_ID,
        auto_approve: bool = False,
        approver: str = "cli:auto",
        render_shorts: bool = True,
        stack_profile: StackProfileDocument | str | Path | None = None,
        existing_job_id: str | None = None,
        stock_curation: dict[str, Any] | None = None,
    ) -> PipelineReport:
        t_all = time.monotonic()
        require_caption_browser(style)
        fmt = brief.get("format", "long_form")
        report = PipelineReport(
            job_id="",
            format=fmt,
            language=str(brief.get("language", "en")),
        )

        if stack_profile is None:
            profile_path = _config_dir() / "profiles" / "offline_fake.yaml"
            profile_doc = load_stack_profile(profile_path)
        elif isinstance(stack_profile, StackProfileDocument):
            profile_doc = stack_profile
        elif isinstance(stack_profile, (str, Path)):
            p = Path(stack_profile)
            if not p.is_file():
                p = _config_dir() / "profiles" / f"{stack_profile}.yaml"
            profile_doc = load_stack_profile(p)
        else:
            raise TypeError(f"Invalid stack_profile: {type(stack_profile)}")

        avatar_binding = profile_doc.bindings.get("avatar")
        rehearsal_profile = profile_doc.name == "offline_lipsync_rehearsal"
        real_avatar_profile = (
            profile_doc.production
            and avatar_binding is not None
            and avatar_binding.adapter == "lipsync_avatar"
            and "avatar" not in profile_doc.not_used
        )
        if rehearsal_profile or real_avatar_profile:
            # Recheck the saved backend on every resume, before any stage runs.
            try:
                offline_backend = json.loads(
                    Path(brief["lipsync"]["backend_config"]).read_text(encoding="utf-8")
                )
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise PipelineFailure(FailureType.USER_INPUT, "Invalid rehearsal backend") from exc
            if rehearsal_profile and offline_backend.get("kind") != "fake":
                raise PipelineFailure(FailureType.POLICY_BLOCKED, "Rehearsal requires fake backend")
            if real_avatar_profile and offline_backend.get("kind") != "hf-jobs":
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED, "Production Avatar profile requires real backend"
                )
            if rehearsal_profile:
                report.warnings.append("SIMULATED OFFLINE REHEARSAL; not real provider output")

        self.current_stack_profile = profile_doc
        self.resolved_bindings = validate_profile(profile_doc, self.registry, production=True)
        self._refuse_if_the_person_cannot_appear(brief, style, fmt, render_shorts)
        targets_doc = _targets_document()
        fmt = brief.get("format", "long_form")
        targets = resolve_targets(
            targets_doc,
            fmt=fmt,
            tenant_id=tenant_id,
            job_overrides=brief.get("target_overrides"),
        )

        profile_hashes = {
            "targets": targets_hash(targets),
            "stack_profile": stack_profile_hash(profile_doc),
            "style_profile": style_profile_hash(style),
        }

        if existing_job_id:
            job = self.session.get(Job, existing_job_id)
            if job is None:
                raise ValueError(f"Job {existing_job_id} not found")
            if "supplied_narration" not in brief:  # a recording always takes its own path
                refuse_another_way(self._steps_so_far(job.id))
            job.state = "running"
            job.resolved_targets_hash = profile_hashes["targets"]
            job.stack_profile_hash = profile_hashes["stack_profile"]
            job.style_profile_hash = profile_hashes["style_profile"]
        else:
            job = Job(
                id=new_id("job"),
                tenant_id=tenant_id,
                title=str(brief.get("topic", "untitled"))[:120],
                state="running",
                format=fmt,
                language=str(brief.get("language", "en")),
                stack_profile=profile_doc.name,
                style_profile=style.name,
                resolved_targets_hash=profile_hashes["targets"],
                stack_profile_hash=profile_hashes["stack_profile"],
                style_profile_hash=profile_hashes["style_profile"],
            )
            self.session.add(job)
        self.session.flush()
        report.job_id = job.id

        # A test video (the owner's decision of 28 Dec): it runs through without
        # waiting at approval 1 and 2, so it is written into the shared spend
        # record against the one total amount the owner approved beforehand.
        # That record is the mark -- nothing else lets a job skip an approval --
        # and `register_test_run` refuses when no approved amount is left.
        if bool(brief.get("test_run")):
            from vp.ledger import shared as shared_spend

            shared_spend.register_test_run(job.id)
            auto_approve = True

        bind_correlation_id(job.id)
        logger = get_logger("vp.pipeline")
        logger.info("pipeline.job_started", job_id=job.id, tenant_id=tenant_id, format=fmt)

        ledger = LedgerService(self.session, targets, job_id=job.id)

        try:
            return self._run_execution(
                job=job,
                report=report,
                brief=brief,
                owner_inserts=owner_inserts,
                style=style,
                profile_doc=profile_doc,
                profile_hashes=profile_hashes,
                tenant_id=tenant_id,
                fmt=fmt,
                targets=targets,
                auto_approve=auto_approve,
                approver=approver,
                render_shorts=render_shorts,
                t_all=t_all,
                stock_curation=stock_curation,
            )
        except Exception as exc:
            failed_stage = getattr(self, "_current_stage", "unknown")
            self._record_job_failure(
                job.id,
                stage=failed_stage,
                exc=exc,
                tenant_id=tenant_id,
                brief=brief,
                style=style,
                stack_profile=profile_doc,
                render_shorts=render_shorts,
            )
            raise

    def _run_execution(
        self,
        *,
        job: Job,
        report: PipelineReport,
        brief: dict[str, Any],
        owner_inserts: list[dict[str, Any]],
        style: StyleProfile,
        profile_doc: StackProfileDocument,
        profile_hashes: dict[str, str],
        tenant_id: str,
        fmt: str,
        targets: Any,
        auto_approve: bool,
        approver: str,
        render_shorts: bool,
        t_all: float,
        stock_curation: dict[str, Any] | None,
    ) -> PipelineReport:
        def C(stage: str) -> StageContext:
            return self._ctx(tenant_id, job.id, stage, profile_hashes)

        t0 = time.monotonic()

        supplied = None
        if "supplied_narration" in brief:
            if not isinstance(brief["supplied_narration"], dict) or not brief["supplied_narration"]:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    "Supplied narration specification is empty or invalid",
                )
            from vp.adapters.supplied_narration import snapshot

            supplied = snapshot(self.store, tenant_id, job.id, brief["supplied_narration"])
            brief = {**brief, "_supplied_narration": supplied}

        # 1. intake + brief normalization ------------------------------------
        raw_brief = dict(brief)
        raw_brief["owner_inserts"] = owner_inserts
        brief_art = self.store.put(
            tenant_id=tenant_id,
            job_id=job.id,
            data=json.dumps(raw_brief, indent=2).encode("utf-8"),
            media_type="application/json",
            synthetic=False,
        )
        brief_res = self._run(
            C("brief"),
            request=BriefNormalizationRequest(
                tenant_id=tenant_id,
                job_id=job.id,
                raw_brief_ref=_as_ref(self.store.ref_dict(brief_art.artifact_id)),
            ),
            result_type=BriefNormalizationResult,
        )
        norm_brief = brief_res.brief
        assert norm_brief is not None, "brief normalization produced no brief"
        language = str(norm_brief.language.value)
        report.language = language
        brief_ref = _as_ref(self.store.ref_dict(brief_res.artifacts[0].artifact_id))
        # The new script stage is off unless the operator sets VP_SCRIPT_STAGE=new.
        new_script = not supplied and new_stage_is_on()
        # Written and read by the owner before this video: nothing of it is paid again.
        ready = None
        if not supplied:
            steps = self._steps_so_far(job.id)
            ready = ready_script(self.store, tenant_id, job.id, brief, steps, new_way=new_script)
        if brief.get("speaking_style") == "friend" and not new_script and not supplied:
            # Said before anything is paid: the old way knows one style and would ignore the choice.
            raise PipelineFailure(
                FailureType.USER_INPUT,
                "The speaking style 'friend' needs the new way of writing (VP_SCRIPT_STAGE=new)",
                {"speaking_style": "friend"},
            )

        # 2. research (format policy: pass time_sensitive and claim_bearing) ---
        is_time_sensitive = bool(
            brief.get("time_sensitive", False)
            or brief.get("is_time_sensitive", False)
            or (brief.get("format_policy") or {}).get("time_sensitive", False)
        )
        topic_category = str(brief.get("topic_category", ""))
        is_claim_bearing = is_time_sensitive or bool("news" in topic_category.lower())
        format_policy = {
            "claim_bearing": is_claim_bearing,
            "time_sensitive": is_time_sensitive,
            "topic_category": topic_category,
            "representation_rules": brief.get("representation_rules"),
            "audience_region": brief.get("audience_region", ""),
            "language": language,
        }
        for key in ("script_style", "topic_en", "offer_facts"):
            if brief.get(key):
                format_policy[key] = brief[key]
        questions: tuple[str, ...] = ()
        stage_params: dict[str, Any] = {}
        if new_script and not ready:
            from vp.providers.ollama import chars_per_second_for

            stage_params = {
                # The saved brief keeps only 80 characters of what the client asked for.
                "request": str(brief.get("topic") or ""),
                "chars_per_second": chars_per_second_for(targets, language),
                "time_sensitive": is_time_sensitive,
            }
            plan_ref = self._run(
                C("script_plan"),
                request=BriefNormalizationRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    raw_brief_ref=brief_ref,
                    params=stage_params,
                ),
                result_type=BriefNormalizationResult,
                adapter_id=PLAN,
            ).artifacts[0]
            plan = json.loads(self.store.get_bytes(plan_ref.artifact_id).decode("utf-8"))
            questions = tuple(plan["questions"])
            stage_params["plan_artifact_id"] = plan_ref.artifact_id

        def _research(queries: tuple[str, ...], **more: Any) -> ArtifactRef:
            found = self._run(
                C("research"),
                request=ResearchRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    topic=str(brief.get("topic", "topic")),
                    format_policy={**format_policy, **more},
                    queries=queries,
                ),
                result_type=ResearchResult,
            )
            ref: ArtifactRef = found.artifacts[0]
            return ref

        # A plan from before has no searches; its job goes on as it began and pays nothing twice.
        searches = tuple(plan.get("searches") or ()) if new_script and not ready else ()
        if ready:
            research_art = _as_ref(self.store.ref_dict(ready[0]))
        elif searches and str(brief.get("script_style") or "") != "marketing":
            research_art = self._research_twice(
                job, C("script_gaps"), brief_ref, _research, searches, stage_params
            )
        else:
            research_art = _research(questions)
        report.timings["intake_research_s"] = round(time.monotonic() - t0, 2)

        # 3. script + evidence review + script review --------------------------
        t1 = time.monotonic()
        strict_checks = bool(brief.get("strict_checks", True))
        guide = load_script_style_guide(
            _config_dir(), str(brief.get("script_style") or "") or None, language
        )
        from vp.providers.ollama import chars_per_second_for

        speech_rate = chars_per_second_for(targets, language)
        script_params: dict[str, Any] = {
            "urdu_chars_per_second": speech_rate,
            "spoken_duration_tolerance_pct": targets.spoken_duration_tolerance_pct,
            "style_guide": guide.text,
            "script_prompt_version": guide.prompt_version,
        }
        if guide.script_style:
            script_params["script_style"] = guide.script_style
        if supplied:
            script_params["supplied_narration"] = supplied
        pipeline_relaxed_warnings: list[str] = []
        script_style_name = str(brief.get("script_style") or "")
        evidence_allows_search = script_style_name != "marketing"

        research_raw = self.store.get_bytes(research_art.artifact_id)
        research_payload = json.loads(research_raw.decode("utf-8")) if research_raw else {}
        gate_sources: list[dict[str, Any]] = []
        for item in research_payload.get("sources") or []:
            if not isinstance(item, dict):
                continue
            row = dict(item)
            if not row.get("excerpt") and not row.get("content"):
                ref = row.get("excerpt_ref") or {}
                art_id = ref.get("artifact_id") if isinstance(ref, dict) else None
                if art_id:
                    with contextlib.suppress(Exception):
                        row["excerpt"] = self.store.get_bytes(art_id).decode(
                            "utf-8", errors="replace"
                        )[:2000]
            gate_sources.append(row)
        from vp.providers.ollama import spoken_char_budget
        from vp.source_gate import (
            extract_source_claims,
            needs_one_shorten,
            sourced_material_failure,
            why_too_little,
        )

        material_failure = sourced_material_failure(
            gate_sources,
            script_style=script_style_name,
            time_sensitive=is_time_sensitive,
        )
        if material_failure:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                material_failure,
                {
                    "why": why_too_little(gate_sources),
                    "script_style": script_style_name,
                    "sources": len(gate_sources),
                },
            )
        source_claims = extract_source_claims(gate_sources)
        if source_claims:
            script_params["source_claims"] = source_claims
        target_s = float(brief.get("target_duration_s") or 0.0)
        if target_s:
            asked_chars, _min_chars, max_chars = spoken_char_budget(
                target_s,
                speech_rate,
                float(targets.spoken_duration_tolerance_pct or 0.15),
            )
            # The tolerance is for the voice. The words are planned for the asked length at most.
            script_params["spoken_char_cap"] = asked_chars
            script_params["max_spoken_chars"] = round(asked_chars * 0.95)
            script_params["excerpt_chars"] = _WRITER_READS
            script_params["excerpt_chars_total"] = 4 * _WRITER_READS

        writer_sources = research_art  # the fact check always reads every page

        def _run_script(params: dict[str, Any]) -> Any:
            return self._run(
                C("script"),
                request=ScriptWritingRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    brief_ref=_as_ref(self.store.ref_dict(brief_res.artifacts[0].artifact_id)),
                    research_ref=writer_sources,
                    strict_checks=strict_checks,
                    params=params,
                ),
                result_type=ScriptWritingResult,
                adapter_id="supplied_script" if supplied else None,
            )

        script_res: Any
        if ready:
            written = json.loads(self.store.get_bytes(ready[1]).decode("utf-8"))
            script_res = SimpleNamespace(
                artifacts=[_as_ref(self.store.ref_dict(ready[1]))],
                warnings=tuple(written.get("warnings") or ()),
            )
        elif new_script:
            script_res = self._run(
                C("script_stage"),
                request=ScriptWritingRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    brief_ref=brief_ref,
                    research_ref=research_art,
                    # Another storyteller is another script; the saved one would come back else.
                    params=stage_params | ({"storyteller": who} if (who := storyteller()) else {}),
                ),
                result_type=ScriptWritingResult,
                adapter_id=SCRIPT,
            )
        else:
            script_res = _run_script(script_params)
        cap = int(script_params.get("spoken_char_cap") or 0)
        if cap and not supplied and not new_script:
            script_bytes = self.store.get_bytes(script_res.artifacts[0].artifact_id)
            script_payload = json.loads(script_bytes.decode("utf-8")) if script_bytes else {}
            spoken_chars = sum(
                len(segment.get("text", ""))
                for segment in script_payload.get("segments", [])
                if isinstance(segment, dict)
            )
            if needs_one_shorten(spoken_chars, cap, bool(script_payload.get("length_shortened"))):
                script_params = {
                    **script_params,
                    "shorten_only": True,
                    "max_spoken_chars": cap,
                    "previous_script": script_bytes.decode("utf-8") if script_bytes else "",
                }
                script_res = _run_script(script_params)

        for w in getattr(script_res, "warnings", ()) or ():
            if w not in pipeline_relaxed_warnings:
                pipeline_relaxed_warnings.append(w)
        script_ref = _as_ref(self.store.ref_dict(script_res.artifacts[0].artifact_id))
        if not supplied and not new_script:
            first_draft = json.loads(self.store.get_bytes(script_ref.artifact_id).decode("utf-8"))
            script_params["outline"] = first_draft.get("outline")

        def _rewrite(note: str) -> Any:
            return _run_script(
                {**script_params, "repair_instruction": note, "repair_instructions": note}
            )

        def _check_facts(ref: ArtifactRef, attempt: int) -> Any:
            return self._run(
                C("evidence"),
                request=EvidenceReviewRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    claims_ref=ref,
                    sources_ref=research_art,
                    allow_repair=False,
                    repair_attempt=attempt,
                    allow_search=evidence_allows_search,
                ),
                result_type=EvidenceReviewResult,
            )

        # Evidence review runs on the script's factual claims against fetched sources
        evidence_res = self._run(
            C("evidence"),
            request=EvidenceReviewRequest(
                tenant_id=tenant_id,
                job_id=job.id,
                claims_ref=script_ref,
                sources_ref=research_art,
                allow_repair=not bool(supplied),
                repair_attempt=0,
                allow_search=evidence_allows_search,
            ),
            result_type=EvidenceReviewResult,
            adapter_id=EVIDENCE if new_script else None,
        )
        evidence_art = evidence_res.artifacts[0]
        if new_script:
            # The stage has repaired what it could. What fails here is a fault, not a draft.
            if risks := list(evidence_res.unresolved_risks):
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    f"EVIDENCE_UNVERIFIED: {'; '.join(risks)}",
                    {"code": "EVIDENCE_UNVERIFIED", "unresolved_risks": risks},
                )
            brief, brief_ref = self._promise_length(job, brief, brief_ref, script_ref)

        # A recording cannot follow an automatically rewritten script.
        if supplied and any(
            str(getattr(c.status, "value", c.status)).lower() in {"unsupported", "conflicting"}
            for c in getattr(evidence_res, "claim_map", [])
        ):
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "Supplied narration has unsupported claims; revise text and recording together",
            )

        # Check for unsupported claims: Item A4 repair round
        claim_map_entries = list(getattr(evidence_res, "claim_map", []))
        unsupported = [
            c
            for c in claim_map_entries
            if (
                getattr(getattr(c, "status", None), "value", getattr(c, "status", None)) or ""
            ).lower()
            in ("unsupported", "conflicting")
        ]
        repaired_sentences: list[dict[str, str]] = []
        repaired_segs: list[dict[str, Any]] = []
        never: set[str] = set()  # sentences that were refused and have no source
        length_as_written = 0  # of the writer's repair, before anything was cut from it
        supplemental_sources: list[dict[str, Any]] = []

        if unsupported:
            script_style = str(brief.get("script_style") or "")
            target_s = float(brief.get("target_duration_s") or 0.0)
            rate = chars_per_second_for(targets, language)
            tol = float(getattr(targets, "spoken_duration_tolerance_pct", 0.15) or 0.15)
            from vp.providers.ollama import (
                drop_short_spoken_segments,
                drop_unsupported_clauses,
                script_json_for_repair,
                spoken_char_budget,
            )

            needed_chars, min_chars, max_chars = (
                spoken_char_budget(target_s, rate, tol) if target_s and rate else (0, 0, 0)
            )
            length_repair_note = (
                f" Keep spoken text between {min_chars} and {max_chars} characters "
                f"(target {needed_chars}). Remove unsupported claims; do not replace them with new facts."
                if needed_chars
                else " Remove unsupported claims; do not replace them with new facts."
            )

            still_unsupported = list(unsupported)
            if script_style != "marketing":
                # 1. Run supplemental searches derived from the claim, including at least one neutral or disconfirming query
                claims_to_recheck = [
                    str(getattr(c, "statement", "") or "").strip() for c in unsupported
                ]
                claims_to_recheck = [stmt for stmt in claims_to_recheck if stmt]
                for stmt in claims_to_recheck[:8]:
                    _emit("claim", stmt)
                if len(claims_to_recheck) > 8:
                    _emit("claim", f"... and {len(claims_to_recheck) - 8} more")
                # One neutral and one disconfirming query for each claim (§A4.1)
                supp_queries = search_queries(str(brief.get("topic", "")), claims_to_recheck)

                supp_res = self._run(
                    C("research"),
                    request=ResearchRequest(
                        tenant_id=tenant_id,
                        job_id=job.id,
                        topic=str(brief.get("topic", "topic")),
                        format_policy=format_policy,
                        queries=tuple(supp_queries),
                        is_supplemental=True,
                    ),
                    result_type=ResearchResult,
                )

                # 2. Fetch and inspect results: combine supplemental sources with research sources
                supp_sources = list(getattr(supp_res, "sources", ()))
                if not supp_sources and getattr(supp_res, "artifacts", None):
                    supp_raw = self.store.get_bytes(supp_res.artifacts[0].artifact_id)
                    supp_data = json.loads(supp_raw.decode("utf-8")) if supp_raw else {}
                    supp_sources = list(supp_data.get("sources", []))
                orig_research_bytes = self.store.get_bytes(research_art.artifact_id)
                orig_research_data = (
                    json.loads(orig_research_bytes.decode("utf-8")) if orig_research_bytes else {}
                )
                existing_sources = list(orig_research_data.get("sources", []))

                for s in supp_sources:
                    s_dict = (
                        s.model_dump(mode="json")
                        if hasattr(s, "model_dump")
                        else (s if isinstance(s, dict) else {})
                    )
                    already = any(
                        isinstance(es, dict) and es.get("url") == s_dict.get("url")
                        for es in existing_sources
                    )
                    if s_dict and s_dict.get("url") and not already:
                        existing_sources.append(s_dict)
                        supplemental_sources.append(s_dict)

                combined_research_data = dict(orig_research_data)
                combined_research_data["sources"] = existing_sources
                comb_row = self.store.put(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    data=json.dumps(combined_research_data, ensure_ascii=False, indent=2).encode(
                        "utf-8"
                    ),
                    media_type="application/json; charset=utf-8",
                    adapter_id="offline_pipeline",
                    adapter_version="1.0.0",
                    exact_params={"job_id": job.id, "supplemental": True},
                )
                research_art = ArtifactRef.model_validate(self.store.ref_dict(comb_row.artifact_id))

                # 3. Re-review the claim against the new sources
                evidence_res = self._run(
                    C("evidence"),
                    request=EvidenceReviewRequest(
                        tenant_id=tenant_id,
                        job_id=job.id,
                        claims_ref=script_ref,
                        sources_ref=research_art,
                        allow_repair=True,
                        repair_attempt=0,
                        allow_search=evidence_allows_search,
                    ),
                    result_type=EvidenceReviewResult,
                )
                evidence_art = evidence_res.artifacts[0]
                claim_map_entries = list(getattr(evidence_res, "claim_map", []))
                still_unsupported = [
                    c
                    for c in claim_map_entries
                    if (
                        getattr(getattr(c, "status", None), "value", getattr(c, "status", None))
                        or ""
                    ).lower()
                    in ("unsupported", "conflicting")
                ]

                useful = useful_sources(supplemental_sources, claim_map_entries)
                if len(useful) < len(supplemental_sources):
                    supplemental_sources = [dict(source) for source in useful]
                    for_writer = {
                        **orig_research_data,
                        "sources": [*orig_research_data.get("sources", []), *supplemental_sources],
                    }
                    writer_row = self.store.put(
                        tenant_id=tenant_id,
                        job_id=job.id,
                        data=json.dumps(for_writer, ensure_ascii=False, indent=2).encode("utf-8"),
                        media_type="application/json; charset=utf-8",
                        adapter_id="offline_pipeline",
                        adapter_version="1.0.0",
                        exact_params={"job_id": job.id, "useful_sources": len(useful)},
                    )
                    writer_sources = _as_ref(self.store.ref_dict(writer_row.artifact_id))
                else:
                    writer_sources = research_art

            # 4. If it is still unsupported, rewrite, qualify or remove the sentence. Then re-extract and re-check the claims it affects.
            if still_unsupported:
                initial_script_raw = self.store.get_bytes(script_res.artifacts[0].artifact_id)
                initial_script_data = (
                    json.loads(initial_script_raw.decode("utf-8")) if initial_script_raw else {}
                )
                initial_segs = initial_script_data.get("segments", [])
                never |= refused_sentences(initial_segs, still_unsupported)

                unsupported_stmts = [
                    getattr(c, "statement", "") or getattr(c, "claim_id", "")
                    for c in still_unsupported
                ]
                repair_prefix = (
                    "The following factual claims remain unsupported. Use only the offer facts in the brief."
                    if script_style == "marketing"
                    else "The following factual claims remain unsupported after supplemental research:"
                )
                current_script_json = script_json_for_repair(initial_segs)
                repair_msg = (
                    f"{repair_prefix} {'; '.join(unsupported_stmts)}. "
                    "Edit the current script; do not start from scratch. "
                    "Remove or qualify only the unsupported sentences; keep the rest. "
                    f"Current script JSON:\n{current_script_json}\n"
                    "Please rewrite, qualify, or remove the sentences containing these claims "
                    "so the script strictly aligns with verified facts. "
                    "Where a refused sentence only opened a new part, write an opening that claims "
                    "no order and no number, or a short question."
                    f"{length_repair_note}"
                )
                # A repair that nobody can use costs the refused sentences, not the run.
                try:
                    script_res = self._run(
                        C("script"),
                        request=ScriptWritingRequest(
                            tenant_id=tenant_id,
                            job_id=job.id,
                            brief_ref=_as_ref(
                                self.store.ref_dict(brief_res.artifacts[0].artifact_id)
                            ),
                            research_ref=writer_sources,
                            strict_checks=strict_checks,
                            params={
                                **script_params,
                                "repair_instruction": repair_msg,
                                "repair_instructions": repair_msg,
                                "unsupported_claims": [
                                    {
                                        "claim_id": getattr(c, "claim_id", ""),
                                        "statement": getattr(c, "statement", ""),
                                    }
                                    for c in still_unsupported
                                ],
                            },
                        ),
                        result_type=ScriptWritingResult,
                    )
                except PipelineFailure as exc:
                    if exc.failure_type != FailureType.INTEGRITY_FAILED:
                        raise
                    _emit(
                        "script_repair", f"not usable, the refused sentences are cut: {exc.message}"
                    )
                for w in getattr(script_res, "warnings", ()) or ():
                    if w not in pipeline_relaxed_warnings:
                        pipeline_relaxed_warnings.append(w)
                script_ref = _as_ref(self.store.ref_dict(script_res.artifacts[0].artifact_id))

                repaired_script_raw = self.store.get_bytes(script_ref.artifact_id)
                repaired_script_data = (
                    json.loads(repaired_script_raw.decode("utf-8")) if repaired_script_raw else {}
                )
                as_written = repaired_script_data.get("segments", [])
                repaired_segs = keep_what_passed(
                    initial_segs, as_written, still_unsupported, longest=needed_chars
                )
                length_as_written = spoken_length(repaired_segs)
                cleaned_segs = drop_short_spoken_segments(without_refused(repaired_segs, never))
                if cleaned_segs != as_written:
                    repaired_script_data = dict(repaired_script_data)
                    repaired_script_data["segments"] = cleaned_segs
                    cleaned_row = self.store.put(
                        tenant_id=tenant_id,
                        job_id=job.id,
                        data=json.dumps(repaired_script_data, ensure_ascii=False, indent=2).encode(
                            "utf-8"
                        ),
                        media_type="application/json; charset=utf-8",
                        adapter_id="offline_pipeline",
                        adapter_version="1.0.0",
                        exact_params={"job_id": job.id, "kept_what_passed": True},
                    )
                    script_ref = _as_ref(self.store.ref_dict(cleaned_row.artifact_id))
                    repaired_segs = cleaned_segs

                repaired_sentences = pair_repaired_segments(initial_segs, repaired_segs)

                # Re-check after the LLM rewrite. allow_repair=True so leftover
                # unsupported clauses can be stripped locally before fail-closed.
                evidence_res = self._run(
                    C("evidence"),
                    request=EvidenceReviewRequest(
                        tenant_id=tenant_id,
                        job_id=job.id,
                        claims_ref=script_ref,
                        sources_ref=research_art,
                        allow_repair=True,
                        repair_attempt=1,
                        allow_search=evidence_allows_search,
                    ),
                    result_type=EvidenceReviewResult,
                )
                evidence_art = evidence_res.artifacts[0]
                claim_map_entries = list(getattr(evidence_res, "claim_map", []))
                final_unsupported = [
                    c
                    for c in claim_map_entries
                    if (
                        getattr(getattr(c, "status", None), "value", getattr(c, "status", None))
                        or ""
                    ).lower()
                    in ("unsupported", "conflicting")
                ]
                never |= refused_sentences(repaired_segs, final_unsupported)
                if len(final_unsupported) > len(still_unsupported):
                    # The repair made it worse. Go back and cut the refused sentences instead.
                    repaired_segs = initial_segs
                    repaired_sentences = []
                    length_as_written = spoken_length(initial_segs)
                    final_unsupported = still_unsupported
                if final_unsupported:
                    stripped_segs = without_refused(
                        drop_unsupported_clauses(repaired_segs, final_unsupported), never
                    )
                    before_keys = [
                        (str(s.get("segment_id")), str(s.get("text") or ""))
                        for s in repaired_segs
                        if isinstance(s, dict)
                    ]
                    after_keys = [
                        (str(s.get("segment_id")), str(s.get("text") or "")) for s in stripped_segs
                    ]
                    if stripped_segs and after_keys != before_keys:
                        stripped_data = dict(repaired_script_data)
                        stripped_data["segments"] = stripped_segs
                        stripped_row = self.store.put(
                            tenant_id=tenant_id,
                            job_id=job.id,
                            data=json.dumps(stripped_data, ensure_ascii=False, indent=2).encode(
                                "utf-8"
                            ),
                            media_type="application/json; charset=utf-8",
                            adapter_id="offline_pipeline",
                            adapter_version="1.0.0",
                            exact_params={"job_id": job.id, "drop_unsupported_clauses": True},
                        )
                        script_ref = _as_ref(self.store.ref_dict(stripped_row.artifact_id))
                        repaired_sentences.extend(
                            pair_repaired_segments(repaired_segs, stripped_segs)
                        )
                        repaired_segs = stripped_segs
                        evidence_res = self._run(
                            C("evidence"),
                            request=EvidenceReviewRequest(
                                tenant_id=tenant_id,
                                job_id=job.id,
                                claims_ref=script_ref,
                                sources_ref=research_art,
                                allow_repair=False,
                                repair_attempt=2,
                                allow_search=evidence_allows_search,
                            ),
                            result_type=EvidenceReviewResult,
                        )
                        evidence_art = evidence_res.artifacts[0]
                        claim_map_entries = list(getattr(evidence_res, "claim_map", []))
                        final_unsupported = [
                            c
                            for c in claim_map_entries
                            if (
                                getattr(
                                    getattr(c, "status", None), "value", getattr(c, "status", None)
                                )
                                or ""
                            ).lower()
                            in ("unsupported", "conflicting")
                        ]
                    if final_unsupported:
                        # A refused sentence always stops the run; strict_checks is about length.
                        claim_rows = []
                        for claim in final_unsupported:
                            status = (
                                getattr(
                                    getattr(claim, "status", None),
                                    "value",
                                    getattr(claim, "status", ""),
                                )
                                or ""
                            )
                            claim_rows.append(
                                {
                                    "claim_id": getattr(claim, "claim_id", ""),
                                    "statement": getattr(claim, "statement", ""),
                                    "status": str(status).lower(),
                                    "note": getattr(claim, "note", ""),
                                }
                            )
                        evidence_report = {
                            "code": "EVIDENCE_UNVERIFIED",
                            "unsupported_count": sum(
                                1 for row in claim_rows if row["status"] == "unsupported"
                            ),
                            "conflicting_count": sum(
                                1 for row in claim_rows if row["status"] == "conflicting"
                            ),
                            "repair_attempt": 2,
                            "claims": claim_rows,
                        }
                        (self.paths.work_dir / "evidence-claims.json").write_text(
                            json.dumps(evidence_report, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8",
                        )
                        raise PipelineFailure(
                            FailureType.POLICY_BLOCKED,
                            "EVIDENCE_UNVERIFIED: evidence review failed closed after the "
                            f"repair round ({len(final_unsupported)} unsupported or conflicting).",
                            evidence_report,
                        )

            if (
                still_unsupported
                and strict_checks
                and 0 < spoken_length(repaired_segs) < min_chars <= length_as_written
            ):
                # Refused sentences were cut and too little is left to say. Settle it here:
                # the voice comes later, is paid by the character, and a recording that is
                # too short stops the run for good.
                longer = self._lengthen_after_cutting(
                    repaired_segs,
                    [str(getattr(c, "statement", "") or "") for c in still_unsupported],
                    (min_chars, needed_chars, max_chars),
                    write=_rewrite,
                    check=_check_facts,
                    job=job,
                    never=never,
                )
                script_ref, evidence_res = longer.ref, longer.result
                evidence_art = evidence_res.artifacts[0]
                repaired_sentences.extend(pair_repaired_segments(repaired_segs, longer.segments))

        def _review(ref: ArtifactRef, evidence: ArtifactRef) -> Any:
            return self._run(
                C("script_review"),
                request=ScriptReviewRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    script_ref=ref,
                    evidence_ref=evidence,
                    strict_checks=strict_checks,
                    topic=str(brief.get("topic") or ""),
                ),
                result_type=ScriptReviewResult,
            )

        review_res = _review(script_ref, evidence_art)
        if not review_res.approved and not supplied and not new_script:
            before_the_no = self._segments(script_ref)
            better = self._improve_after_no(
                script_ref,
                review_res,
                topic=str(brief.get("topic") or ""),
                limits=(_min_chars, asked_chars, asked_chars) if target_s else (0, 0, 0),
                write=_rewrite,
                check=_check_facts,
                review_again=_review,
                job=job,
                never=never,
            )
            if better is not None:
                script_ref, evidence_res, review_res = better
                evidence_art = evidence_res.artifacts[0]
                repaired_sentences.extend(
                    pair_repaired_segments(before_the_no, self._segments(script_ref))
                )
        if not review_res.approved:
            reasons = list(getattr(review_res, "reasons", ()) or getattr(review_res, "issues", ()))
            reasons_str = "; ".join(reasons)
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"Editorial script review rejected script before approval 1: {reasons_str}",
                {
                    "stage": "script_review",
                    "verdict": getattr(review_res, "verdict", "reject"),
                    "reasons": reasons,
                    "script_sha256": getattr(review_res, "script_sha256", ""),
                },
            )

        # 4. shot plan ----------------------------------------------------------
        shot_params: dict[str, Any] = {
            "pacing": style.pacing.model_dump(mode="json"),
            "portrait_layout": getattr(style, "portrait_layout", "full_frame"),
        }

        def _shot_source_allowed(cap: str) -> bool:
            return not (
                self.resolved_bindings.get(cap, {}).get("not_used", False)
                or cap in getattr(self.current_stack_profile, "not_used", ())
            )

        shot_params["allowed_visual_sources"] = planned_visual_sources(
            brief.get("presenter"),
            avatar_enabled=_shot_source_allowed("avatar"),
        )
        if str(brief.get("script_style") or "") in ("", "news"):
            shot_params["visual_news_guide"] = (
                _config_dir() / "style_guides" / "visual_news.md"
            ).read_text(encoding="utf-8")
        shots_res = self._run(
            C("shot_planning"),
            request=ShotPlanningRequest(
                tenant_id=tenant_id,
                job_id=job.id,
                script_ref=script_ref,
                brief_ref=brief_ref,
                params=shot_params,
            ),
            result_type=ShotPlanningResult,
        )
        shots_ref = _as_ref(self.store.ref_dict(shots_res.artifacts[0].artifact_id))
        if (
            self._speaking_person()
            and presenter_asked_for(brief)
            and style.portrait_layout != "presenter_top"
        ):
            from vp.adapters.lipsync_person import show_the_person

            plan = json.loads(self.store.get_bytes(shots_ref.artifact_id).decode("utf-8"))
            plan["scenes"] = show_the_person(plan["scenes"])
            shown = self.store.put(
                tenant_id=tenant_id,
                job_id=job.id,
                data=json.dumps(plan, ensure_ascii=False).encode("utf-8"),
                media_type="application/json",
                adapter_id="show_the_person",
                adapter_version="1",
                parent_ids=(shots_ref.artifact_id,),
            )
            shots_ref = _as_ref(self.store.ref_dict(shown.artifact_id))

        # Validate shot plan against profile before approval 1 (§2.6)
        def is_not_used(cap: str) -> bool:
            return bool(
                self.resolved_bindings.get(cap, {}).get("not_used", False)
                or cap in getattr(self.current_stack_profile, "not_used", ())
            )

        scenes_plan = getattr(shots_res, "scenes", ())
        for sc in scenes_plan:
            v_src = getattr(sc, "visual_source", "")
            if (
                getattr(style, "portrait_layout", "full_frame") == "presenter_top"
                and v_src != "stock"
            ):
                raise PipelineFailure(
                    FailureType.USER_INPUT,
                    "Presenter-top portrait requires stock coverage for every planned scene",
                )
            if v_src == "avatar" and is_not_used("avatar"):
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    "Shot plan requested avatar scenes, but avatar capability is disabled (not_used) in this profile.",
                )
            if v_src == "generated_video" and is_not_used("video_generation"):
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    "Shot plan requested AI video generation, but video_generation is disabled (not_used) in this profile.",
                )
            if v_src == "generated_image" and is_not_used("image_generation"):
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    "Shot plan requested AI image generation, but image_generation is disabled (not_used) in this profile.",
                )
            source_error = visual_source_error(v_src, shot_params.get("allowed_visual_sources"))
            if source_error:
                raise PipelineFailure(FailureType.POLICY_BLOCKED, source_error)
        self._refuse_a_plan_without_the_person(brief, style, fmt, render_shorts, shots_ref)

        # Bind reviewed script text to bundle by hash (§2.2)
        reviewed_script_sha = getattr(review_res, "script_sha256", "") or script_ref.sha256
        if (
            getattr(review_res, "script_sha256", "")
            and review_res.script_sha256 != script_ref.sha256
        ):
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"Reviewed script hash ({review_res.script_sha256}) does not match script artifact hash ({script_ref.sha256})",
                {"reviewed_sha256": review_res.script_sha256, "bundle_sha256": script_ref.sha256},
            )

        # Spoken duration estimation from Urdu script characters
        script_raw = self.store.get_bytes(script_ref.artifact_id)
        script_data = json.loads(script_raw.decode("utf-8")) if script_raw else {}
        script_segments = script_data.get("segments", [])
        urdu_char_count = sum(
            len(s.get("text", "")) for s in script_segments if isinstance(s, dict)
        )
        declared_duration_s = sum(
            float(s.get("target_duration_s", 0.0))
            for s in script_segments
            if isinstance(s, dict) and s.get("target_duration_s") is not None
        )
        rate = chars_per_second_for(targets, language)
        estimated_spoken_duration_s = round(urdu_char_count / rate, 1) if rate > 0 else 0.0

        # Check for Latin words in Urdu narration (§B3)
        allowlist_set = set(getattr(targets, "latin_script_allowlist", ()))
        allowlist_norm = {w.lower() for w in allowlist_set} | {w.upper() for w in allowlist_set}
        flagged_latin_words: list[str] = []
        if language == "ur":
            script_flagged = script_data.get("flagged_latin_words")
            if script_flagged is not None and isinstance(script_flagged, list):
                flagged_latin_words = list(script_flagged)
            else:
                for s in script_segments:
                    txt = s.get("text", "") if isinstance(s, dict) else ""
                    for w in re.findall(r"\b[A-Za-z]+(?:\.[A-Za-z]+)*\b", txt):
                        if (
                            w not in allowlist_set
                            and w.lower() not in allowlist_norm
                            and w.upper() not in allowlist_norm
                            and w not in flagged_latin_words
                        ):
                            flagged_latin_words.append(w)

        claim_map_entries = getattr(evidence_res, "claim_map", [])
        research_raw = self.store.get_bytes(research_art.artifact_id)
        research_data = json.loads(research_raw.decode("utf-8")) if research_raw else {}
        sources: list[dict[str, Any]] = []
        for s in research_data.get("sources", []):
            if isinstance(s, dict):
                sources.append(s)
            elif isinstance(s, str):
                sources.append({"title": s, "url": s})
        for c in claim_map_entries:
            s_url = getattr(c, "source_url", None)
            s_name = getattr(c, "source", None) or getattr(c, "source_title", None)
            if s_url and not any(
                isinstance(existing, dict) and existing.get("url") == s_url for existing in sources
            ):
                sources.append({"title": s_name or s_url, "url": s_url})

        estimated_cost: dict[str, Any] = {
            "estimated_usd": 0.0,
            "currency": "USD",
        }
        try:
            from vp.db.models import LedgerEntry
            from vp.ledger.service import job_spend_usd

            ledger_rows = self.session.query(LedgerEntry).filter_by(job_id=job.id).all()
            if ledger_rows:
                estimated_cost["estimated_usd"] = job_spend_usd(ledger_rows)
        except Exception:
            pass

        unsupported_claims_list = [
            {
                "claim_id": getattr(c, "claim_id", ""),
                "statement": getattr(c, "statement", ""),
                "note": getattr(c, "note", ""),
            }
            for c in claim_map_entries
            if (
                getattr(getattr(c, "status", None), "value", getattr(c, "status", None)) or ""
            ).lower()
            == "unsupported"
        ]
        has_unsupported = len(unsupported_claims_list) > 0

        undated_factual_claims_list = [
            {
                "claim_id": getattr(c, "claim_id", ""),
                "statement": getattr(c, "statement", ""),
                "status": (
                    c.status.value
                    if hasattr(getattr(c, "status", None), "value")
                    else str(getattr(c, "status", ""))
                ),
            }
            for c in claim_map_entries
            if (
                getattr(getattr(c, "status", None), "value", getattr(c, "status", None)) or ""
            ).lower()
            != "opinion"
            and (
                not getattr(c, "publication_date", None)
                or getattr(c, "publication_date", None) == "unknown"
            )
        ]

        single_source_claims_list: list[dict[str, Any]] = []
        if brief.get("script_style") != "marketing":
            single_source_claims_list = [
                {
                    "claim_id": getattr(c, "claim_id", ""),
                    "statement": getattr(c, "statement", ""),
                    "source_ids": list(getattr(c, "source_ids", ()) or ()),
                }
                for c in claim_map_entries
                if (
                    getattr(getattr(c, "status", None), "value", getattr(c, "status", None)) or ""
                ).lower()
                not in ("opinion", "not_applicable")
                and len(set(getattr(c, "source_ids", ()) or ())) < 2
            ]

        evidence_raw = self.store.get_bytes(evidence_art.artifact_id)
        evidence_sha256 = (
            sha256_hex(evidence_raw)
            if evidence_raw
            else getattr(evidence_art, "sha256", evidence_art.artifact_id)
        )

        rubric_scores = getattr(review_res, "rubric_scores", {})
        if not isinstance(rubric_scores, dict):
            rubric_scores = {}
        approval1_bundle = {
            "supplied_narration": supplied,
            "kind": "approval1",
            "job_id": job.id,
            "strict_checks": strict_checks,
            "test_mode": not strict_checks,
            "test_mode_notice": "TEST MODE: checks relaxed" if not strict_checks else "",
            "warnings": list(pipeline_relaxed_warnings),
            "profile_hashes": profile_hashes,
            "script_ref": script_ref.model_dump(mode="json"),
            "script_sha256": reviewed_script_sha,
            "evidence_sha256": evidence_sha256,
            "repaired_sentences": repaired_sentences,
            "supplemental_sources": supplemental_sources,
            "time_sensitive": is_time_sensitive,
            "undated_factual_claims": undated_factual_claims_list,
            "has_undated_factual_claims": len(undated_factual_claims_list) > 0,
            "single_source_factual_claims": single_source_claims_list,
            "research_summary": research_data.get("research_summary"),
            "script_style": brief.get("script_style"),
            "flagged_latin_words": flagged_latin_words,
            "has_flagged_latin_words": len(flagged_latin_words) > 0,
            "review_verdict": getattr(review_res, "verdict", "approve"),
            "rubric_scores": rubric_scores,
            "review_reasons": list(
                getattr(review_res, "reasons", ()) or getattr(review_res, "issues", ())
            ),
            "shots_ref": shots_ref.model_dump(mode="json"),
            "urdu_char_count": urdu_char_count,
            "estimated_spoken_duration_s": estimated_spoken_duration_s,
            "declared_duration_s": declared_duration_s,
            "chars_per_second_rate": rate,
            "sources": sources,
            "research_findings": research_data.get("findings", research_data.get("summary", "")),
            "estimated_cost": estimated_cost,
            "has_unsupported_claims": has_unsupported,
            "unsupported_claims": unsupported_claims_list,
            "unsupported_claims_count": len(unsupported_claims_list),
            "claim_map": [
                {
                    "claim_id": getattr(c, "claim_id", ""),
                    "statement": getattr(c, "statement", ""),
                    "status": (
                        c.status.value
                        if hasattr(getattr(c, "status", None), "value")
                        else str(getattr(c, "status", ""))
                    ),
                    "source": getattr(c, "source", None),
                    "source_url": getattr(c, "source_url", None),
                    "publication_date": getattr(c, "publication_date", "unknown") or "unknown",
                    "retrieval_date": getattr(c, "retrieval_date", None),
                    "source_ids": list(getattr(c, "source_ids", ())),
                    "note": getattr(c, "note", ""),
                }
                if hasattr(c, "claim_id")
                else c
                for c in claim_map_entries
            ],
            "unresolved_risks": list(getattr(evidence_res, "unresolved_risks", ())),
        }
        if new_script:
            approval1_bundle["title"] = script_data["title"]
            approval1_bundle["opening_text"] = script_data["opening_text"]
            approval1_bundle["promised_duration_s"] = brief["promised_duration_s"]
            # Scripts saved before 31 December 2026 have neither. Filled in, the bundle would no
            # longer be the one a person approved, so it stays as it was.
            for key in ("speaking_style", "for_readers"):
                if key in script_data:
                    approval1_bundle[key] = script_data[key]
        for w in pipeline_relaxed_warnings:
            if w not in report.warnings:
                report.warnings.append(w)
        apr1 = create_approval(
            self.session,
            tenant_id=tenant_id,
            job_id=job.id,
            kind="approval1",
            bundle=approval1_bundle,
        )
        # A text that still sounds written waits for a person, also in a test video: the voice is the
        # next thing that costs money. Approved and resumed, the job goes on from here. In a test
        # video the Script lead's "final" for exactly this text is enough when all marks are about
        # the style. Without any "final" a marked test video goes on too, and the owner reads those
        # sentences afterwards (the owner, 1 January 2027: "Yes, let them go on"). A mark about the
        # facts, a promise or the thread waits as before, and so does a "final" for another text.
        for_readers = approval1_bundle.get("for_readers") or []
        final = None
        only_sound = False
        if auto_approve and for_readers:
            from vp.ledger import shared as shared_spend

            final = lead_final(self.store, tenant_id, job.id, script_data)
            only_sound = (
                final is None and not beyond_style(script_data) and shared_spend.is_test_run(job.id)
            )
            if final is not None and final.problem:
                report.warnings.append(
                    f"The {LEAD}'s final does not count here, a person decides: {final.problem}"
                )
                final = None
        if final is not None:
            _refuse_auto_approve_on_real_job(self.session, job)
            said = (
                f"the {LEAD} called exactly this text final at {final.at}; "
                f"{len(for_readers)} sentence(s) marked for style only stay as they are"
            )
            decide(
                self.session,
                approval_id=apr1.id,
                decision="approved",
                decided_by=LEAD,
                approver_role=LEAD_FINAL,
                notes=f"{said} ({_automatic_note(self.session, job)})",
                bundle_hash=apr1.required_config_hash,
            )
            report.warnings.append(f"Approval 1: {said}.")
        elif auto_approve and (only_sound or not for_readers):
            _refuse_auto_approve_on_real_job(self.session, job)
            listed = ""
            if only_sound:
                listed = (
                    f"; {len(for_readers)} sentence(s) that only sound written stay as they are"
                )
                report.warnings += [
                    f"This sentence still sounds written, not spoken: {mark.get('text', '')} "
                    f"({mark.get('reason', '')})"
                    for mark in for_readers
                ]
            decide(
                self.session,
                approval_id=apr1.id,
                decision="approved",
                decided_by=approver,
                approver_role=AUTOMATIC_TEST,
                notes=(
                    f"approval1 approved automatically "
                    f"({_automatic_note(self.session, job)}){listed}"
                ),
                bundle_hash=apr1.required_config_hash,
            )
        if final is not None or (auto_approve and (only_sound or not for_readers)):
            require_approved(
                self.session,
                job_id=job.id,
                kind="approval1",
                current_bundle_hash=canonical_hash(approval1_bundle),
            )
            report.approvals["approval1"] = apr1.id
            report.timings["plan_to_approval1_s"] = round(time.monotonic() - t1, 2)
        else:
            checkpoint_data = {
                "tenant_id": tenant_id,
                "topic": str(brief.get("topic", "topic")),
                "language": language,
                "strict_checks": strict_checks,
                "test_mode": not strict_checks,
                "warnings": list(pipeline_relaxed_warnings),
                "fmt": fmt,
                "render_shorts": render_shorts,
                "profile_hashes": profile_hashes,
                "script_ref": script_ref.model_dump(mode="json"),
                "shots_ref": shots_ref.model_dump(mode="json"),
                "style_profile": style.model_dump(mode="json"),
                "style_name": style.name,
                "stack_profile_name": job.stack_profile or "baseline_external_disabled",
                "stack_profile_data": profile_doc.model_dump(mode="json"),
                "report_artifacts": report.artifacts,
                "report_timings": report.timings,
                "owner_inserts": owner_inserts,
                "brief": brief,
                **({"stock_curation": stock_curation} if stock_curation else {}),
                "approval1_bundle": approval1_bundle,
                "t_all": t_all,
                "t1": t1,
            }
            self._save_checkpoint(job.id, checkpoint_data)
            job.state = "waiting_approval_1"
            self.session.commit()
            report.status = "waiting_approval"
            report.approvals["approval1"] = apr1.id
            report.errors.append(
                f"Paused at Approval 1: planning bundle ready for human review. "
                f"Run 'vp approve {job.id} approval1' then 'vp resume {job.id}'."
            )
            return report

        # resume will run steps 5-7
        rep_mid = self._run_step5_to_7(
            job=job,
            report=report,
            tenant_id=tenant_id,
            profile_hashes=profile_hashes,
            script_ref=script_ref,
            shots_ref=shots_ref,
            language=language,
            fmt=fmt,
            style=style,
            targets=targets,
            brief=brief,
            owner_inserts=owner_inserts,
            t1=t1,
            stock_curation=stock_curation,
        )

        timeline_ref = rep_mid["timeline_ref"]
        tl_hash = rep_mid["tl_hash"]
        total_duration = rep_mid["total_duration"]
        assets = rep_mid["assets"]
        stock_res = rep_mid["stock_res"]
        synthetic_components = rep_mid["synthetic_components"]
        word_timings = rep_mid["word_timings"]

        rep8 = self._run_step8(
            job=job,
            report=report,
            tenant_id=tenant_id,
            timeline_ref=timeline_ref,
            tl_hash=tl_hash,
            fmt=fmt,
            language=language,
            style=style,
            targets=targets,
            total_duration=total_duration,
            assets=assets,
            owner_inserts=owner_inserts,
            stock_res=stock_res,
            brief=brief,
            synthetic_components=synthetic_components,
            word_timings=word_timings,
            profile_hashes=profile_hashes,
            auto_approve=auto_approve,
            approver=approver,
            checkpoint_data=None,
            scenes_matching_own_query_count=rep_mid.get("scenes_matching_own_query_count"),
            total_stock_scenes_count=rep_mid.get("total_stock_scenes_count"),
        )
        if rep8.status == "waiting_approval":
            return rep8

        return self._run_step9_to_11(
            job=job,
            report=report,
            tenant_id=tenant_id,
            timeline_ref=timeline_ref,
            fmt=fmt,
            language=language,
            style=style,
            targets=targets,
            total_duration=total_duration,
            render_shorts=render_shorts,
            publishing_blocked=rep8.qc.get("policy", {}).get("publishing_blocked", False),
            script_ref=script_ref,
            synthetic_components=synthetic_components,
            word_timings=word_timings,
            profile_hashes=profile_hashes,
            t_all=t_all,
            t4=rep8.timings.get("proxy_start_t4", time.monotonic()),
            brief=brief,
            brief_ref=_as_ref(self.store.ref_dict(brief_res.artifacts[0].artifact_id)),
        )

    def _run_step5_to_7(
        self,
        *,
        job: Job,
        report: PipelineReport,
        tenant_id: str,
        profile_hashes: dict[str, str],
        script_ref: Any,
        shots_ref: Any,
        language: str,
        fmt: str,
        style: Any,
        targets: Any,
        brief: dict[str, Any],
        owner_inserts: list[dict[str, Any]],
        t1: float,
        stock_curation: dict[str, Any] | None = None,
        excluded_clip_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        def C(stage: str) -> StageContext:
            return self._ctx(tenant_id, job.id, stage, profile_hashes)

        # A job paused before the pace check existed can carry a style that never passes it.
        # Said here, before footage and voice are paid.
        if problem := pacing_problem(style.pacing.min_shot_s, style.pacing.max_shot_s):
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"This job was saved with an old version of the style {style.name!r} that can "
                f"never pass the rhythm check: {problem}. Start a new job; nothing more was paid.",
            )
        require_caption_browser(style)
        insert_meta = {i["media"]["artifact_id"]: self._insert_media_meta(i) for i in owner_inserts}

        ledger = LedgerService(self.session, targets, job_id=job.id)
        topic = str(brief.get("topic", "topic"))
        # A shorter script: from here on the job uses the length the script promised.
        asked_duration_s = brief.get("target_duration_s")
        if promised := brief.get("promised_duration_s"):
            brief = {**brief, "target_duration_s": promised}

        import json

        shots = json.loads(self.store.get_bytes(shots_ref.artifact_id).decode("utf-8"))
        scene_sources = {s["scene_id"]: s.get("visual_source") for s in shots.get("scenes", [])}

        def is_not_used(cap: str) -> bool:
            return bool(
                self.resolved_bindings.get(cap, {}).get("not_used", False)
                or cap in getattr(self.current_stack_profile, "not_used", ())
            )

        split_portrait = getattr(style, "portrait_layout", "full_frame") == "presenter_top"
        person = self._speaking_person() and presenter_asked_for(brief)
        if person:
            from vp.adapters.lipsync_person import Person, amount_is_named

            amount_is_named(job.id)
            Person.of(brief).carry_over_rights(self.session, tenant_id, self._voice_id(brief))
        if ("avatar" in scene_sources.values() or split_portrait) and is_not_used("avatar"):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "Shot plan requested avatar scenes, but avatar capability is disabled (not_used) in this production profile.",
            )
        if any(
            s.get("visual_source") == "generated_video" for s in shots.get("scenes", [])
        ) and is_not_used("video_generation"):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "Shot plan requested AI video generation, but video_generation is disabled (not_used) in this production profile.",
            )
        if any(
            s.get("visual_source") == "generated_image" for s in shots.get("scenes", [])
        ) and is_not_used("image_generation"):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "Shot plan requested AI image generation, but image_generation is disabled (not_used) in this production profile.",
            )

        # 5a. Free steps: stock footage search & download BEFORE paid voice call (§2.2)
        stock_queries: list[str] = []
        for sc in shots.get("scenes", []):
            vq = str(sc.get("visual_query") or "").strip()
            if vq and all(ord(c) < 128 for c in vq):
                if vq not in stock_queries:
                    stock_queries.append(vq)
        if not stock_queries:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "Shot plan contains no usable English visual queries for stock footage search",
                {"scenes": shots.get("scenes", [])},
            )

        real_pixabay = (
            getattr(self, "resolved_bindings", {}).get("stock_broll", {}).get("adapter")
            == "pixabay_stock"
        )
        curation = stock_curation or {}
        curated_ids = curation.get("allowed_pixabay_ids") or []
        curated_reuse = bool(real_pixabay and curated_ids and curation.get("allow_reuse", False))
        ranked_scenes = tuple(
            scene
            for scene in shots.get("scenes", [])
            if scene.get("main_subject") and scene.get("visual_queries")
        )
        ranked_reuse = bool(
            real_pixabay and not curated_ids and len(ranked_scenes) == len(shots.get("scenes", []))
        )
        visual_story = bool(
            ranked_scenes and all(s.get("context") and s.get("shot_size") for s in ranked_scenes)
        )
        stock_rules = brief.get("representation_rules")
        if curated_ids:
            stock_rules = {
                **(stock_rules if isinstance(stock_rules, dict) else {}),
                "allowed_pixabay_ids": curated_ids,
            }
        # The client's last videos must not lend their clips to this one.
        earlier = shown.earlier_clips(tenant_id, job.id) if real_pixabay and not curated_ids else []
        excluded = [
            str(item) for item in dict.fromkeys([*(excluded_clip_ids or []), *earlier]) if str(item)
        ]
        if excluded:
            stock_rules = {
                **(stock_rules if isinstance(stock_rules, dict) else {}),
                "excluded_pixabay_ids": excluded,
            }
        paced_stock = False
        stock_shots_needed = 0
        stock_limit = min(12, max(4, len(shots.get("scenes", []))))
        if real_pixabay:
            stock_limit = min(100, max(stock_limit, len(shots.get("scenes", []))))
        if real_pixabay:
            expected_s = float(
                brief.get("target_duration_s")
                or (
                    targets.long_target_duration_s
                    if fmt == "long_form"
                    else targets.shorts_target_duration_s
                )
            )
            max_shot_s = float(style.pacing.max_shot_s)
            if max_shot_s <= 0.5:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    "Pacing max_shot_s must exceed transition duration",
                )
            stock_shots_needed = math.ceil((expected_s - 0.5) / (max_shot_s - 0.5))
            if stock_shots_needed <= 30:
                paced_stock = True
                stock_limit = min(30, stock_shots_needed + 4)

        written = json.loads(self.store.get_bytes(script_ref.artifact_id).decode("utf-8"))
        stock_params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "job_id": job.id,
            "queries": tuple(stock_queries),
            "aspect_ratio": "16:9" if fmt == "long_form" else "9:16",
            "max_candidates": stock_limit,
            "params": {
                **_stock_stage_identity(),
                **_video_about(brief),
                **_first_picture(written),
            },
            "representation_rules": stock_rules,
            "scenes": ranked_scenes if ranked_reuse else (),
            "language": language,
        }
        made_by = getattr(self, "resolved_bindings", {}).get("image_generation", {})
        picture_model = made_by.get("adapter") == "openrouter_pictures" and not is_not_used(
            "image_generation"
        )
        if picture_model:
            stock_params["params"]["made_pictures"] = {"model": made_by.get("model") or ""}
        owner_dir = str(brief.get("owner_stock_dir") or "").strip()
        owner_approved = str(brief.get("owner_stock_rights_confirmed_by") or "").strip()
        if owner_dir and owner_approved:
            stock_params["owner_media_dir"] = owner_dir
        stock_res = self._run(
            C("stock"),
            request=StockSearchRequest(**stock_params),
            result_type=StockSearchResult,
        )

        if not stock_res.artifacts:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"Zero usable stock clips returned for visual queries: {stock_queries}",
                {"queries": stock_queries},
            )
        minimum_stock = (
            len(ranked_scenes)
            if visual_story
            else (
                math.ceil(stock_shots_needed / 2)
                if (curated_reuse or ranked_reuse)
                else stock_shots_needed
            )
        )
        if paced_stock and len(stock_res.artifacts) < minimum_stock:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"Only {len(stock_res.artifacts)} moving stock clips for {stock_shots_needed} paced shots"
                f" (minimum {minimum_stock}); stopping before paid voice",
            )

        stock_refs = [_as_ref(self.store.ref_dict(art.artifact_id)) for art in stock_res.artifacts]
        stock_cands = list(getattr(stock_res, "candidates", ()))
        if visual_story:
            candidate_by_scene = {c.scene_id: c for c in stock_cands}
            for scene in shots["scenes"]:
                if candidate_by_scene[scene["scene_id"]].media_kind != "card":
                    scene["card_kind"] = ""
            # The plan request must see whether a card was actually selected.
            row = self.store.put(
                tenant_id=tenant_id,
                job_id=job.id,
                data=json.dumps(shots, ensure_ascii=False).encode("utf-8"),
                media_type="application/json",
                adapter_id="visual_story",
                adapter_version="1",
                exact_params={"selected_media": True},
            )
            shots_ref = _as_ref(self.store.ref_dict(row.artifact_id))
        report.metrics["stock_selection"] = [
            candidate.model_dump(mode="json") for candidate in stock_cands
        ]
        stock_clip_dicts = [
            _stock_clip_dict(r, stock_cands[i] if i < len(stock_cands) else None)
            for i, r in enumerate(stock_refs)
        ]

        assets: dict[str, Any] = {
            "stock": stock_clip_dicts[0]
            if stock_clip_dicts
            else stock_refs[0].model_dump(mode="json"),
            "stock_clips": stock_clip_dicts,
        }
        media_meta: dict[str, dict[str, Any]] = {}
        for i, sref in enumerate(stock_refs):
            dur = (
                float(stock_cands[i].duration_s)
                if i < len(stock_cands) and stock_cands[i].duration_s
                else 15.0
            )
            media_meta[sref.artifact_id] = {
                "duration_s": dur,
                "kind": "video" if sref.media_type.startswith("video/") else "photo",
            }

        # 5b. narration and word timings: supplied artifacts or selected provider.
        supplied = brief.get("_supplied_narration")
        voice_binding = self.resolved_bindings.get("voice", {})
        voice_res = self._run(
            C("voice"),
            request=VoiceRequest(
                tenant_id=tenant_id,
                job_id=job.id,
                text_ref=script_ref,
                language=Lang(language),
                voice_id=voice_binding.get("voice_id"),
                model_id=voice_binding.get("model"),
                params={"supplied_narration": supplied} if supplied else {},
            ),
            result_type=VoiceResult,
            adapter_id="supplied_voice" if supplied else None,
        )
        narration_ref = _as_ref(self.store.ref_dict(voice_res.artifacts[0].artifact_id))
        timings_ref = _as_ref(self.store.ref_dict(voice_res.artifacts[1].artifact_id))
        word_timings: list[dict[str, Any]] = [
            w.model_dump(mode="json") for w in (voice_res.word_timings or ())
        ]
        # Places to check by ear. They inform the owner; no check reads them.
        by_ear = listen.for_report(self.store.get_bytes(timings_ref.artifact_id))
        if by_ear:
            report.qc["voice"] = by_ear
        if not voice_res.measured_duration_s:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                "The voice came back without its length, so the video could cut it off",
            )
        narration_duration = float(voice_res.measured_duration_s)
        report.timings["script_voice_s"] = round(time.monotonic() - t1, 2)
        assets["narration"] = narration_ref.model_dump(mode="json")

        # Item B2: Measure real narration length post-synthesis, record metrics, and gate before rendering
        script_dict = json.loads(self.store.get_bytes(script_ref.artifact_id).decode("utf-8"))
        narration_text = "".join(
            str(seg.get("text", "")) for seg in script_dict.get("segments", [])
        )
        script_char_count = len(narration_text.strip())
        target_duration_s = float(
            brief.get("target_duration_s")
            or (
                targets.long_target_duration_s
                if fmt == "long_form"
                else targets.shorts_target_duration_s
            )
        )
        tol_pct = float(getattr(targets, "spoken_duration_tolerance_pct", 0.15))
        min_dur = target_duration_s * (1.0 - tol_pct)
        # A shorter script lowers only the lower limit. A slow voice may still fill the asked length.
        max_dur = float(asked_duration_s or target_duration_s) * (1.0 + tol_pct)
        from vp.providers.ollama import chars_per_second_for

        configured_cps = chars_per_second_for(targets, language)
        measured_cps = (
            round(script_char_count / narration_duration, 2) if narration_duration > 0 else 0.0
        )

        report.timings["actual_audio_duration_s"] = round(narration_duration, 2)
        report.metrics["actual_audio_duration_s"] = round(narration_duration, 2)
        report.metrics["measured_urdu_chars_per_second"] = measured_cps
        report.metrics["configured_urdu_chars_per_second"] = configured_cps
        report.metrics["script_char_count"] = script_char_count

        if narration_duration < min_dur or narration_duration > max_dur:
            strict_checks = bool(brief.get("strict_checks", True))
            b2_warn = (
                f"Post-narration length check (B2): synthesized narration duration {narration_duration:.1f}s "
                f"is outside allowed tolerance range [{min_dur:.1f}s, {max_dur:.1f}s] "
                f"(target: {target_duration_s:.1f}s, tolerance: ±{tol_pct * 100:.0f}%). "
                f"Script character count: {script_char_count}. "
                f"Measured rate: {measured_cps:.1f} chars/s (configured: {configured_cps:.1f} chars/s)."
            )
            if strict_checks:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    f"Synthesized narration duration {narration_duration:.1f}s is outside allowed tolerance range "
                    f"[{min_dur:.1f}s, {max_dur:.1f}s] (target: {target_duration_s:.1f}s, tolerance: ±{tol_pct * 100:.0f}%). "
                    f"Script character count: {script_char_count}. Measured rate: {measured_cps:.1f} chars/s "
                    f"(configured: {configured_cps:.1f} chars/s). Re-synthesizing or rewriting is not performed automatically.",
                    detail={
                        "actual_audio_duration_s": round(narration_duration, 2),
                        "target_duration_s": target_duration_s,
                        "tolerance_pct": tol_pct,
                        "min_duration_s": round(min_dur, 2),
                        "max_duration_s": round(max_dur, 2),
                        "script_char_count": script_char_count,
                        "measured_chars_per_second": measured_cps,
                        "configured_chars_per_second": configured_cps,
                    },
                )
            else:
                _logger.warning("pipeline.strict_checks_relaxed", check="B2", warning=b2_warn)
                report.warnings.append(b2_warn)

        # 6. parallel asset production (sequential offline) --------------------
        t2 = time.monotonic()
        synthetic_components: list[str] = []

        if not person and ("avatar" in scene_sources.values() or split_portrait):
            avatar_request = AvatarRequest(
                tenant_id=tenant_id,
                job_id=job.id,
                narration_ref=narration_ref,
                timing_map_ref=timings_ref,
                language=Lang(language),
                duration_s=narration_duration,
                aspect_ratio="16:9" if fmt == "long_form" else "9:16",
                continuity_group="cg_main",
            )
            binding = self.current_stack_profile.bindings.get("avatar")
            if binding is not None and binding.adapter == "lipsync_avatar":
                from vp.adapters.lipsync_inputs import bind_lipsync_inputs

                avatar_request = bind_lipsync_inputs(
                    avatar_request, brief.get("lipsync"), self.store
                )
            avatar_res = self._run(
                C("avatar"),
                request=avatar_request,
                result_type=AvatarResult,
            )
            avatar_ref = _as_ref(self.store.ref_dict(avatar_res.artifacts[0].artifact_id))
            assets["avatar"] = avatar_ref.model_dump(mode="json")
            report.artifacts["avatar"] = avatar_ref.artifact_id
            media_meta[avatar_ref.artifact_id] = {
                "duration_s": narration_duration,
                "kind": "video",
            }
            if binding is not None and binding.adapter == "lipsync_avatar":
                media_meta[avatar_ref.artifact_id]["narration_aligned"] = True
                media_meta[avatar_ref.artifact_id]["duration_s"] = max(
                    narration_duration,
                    math.ceil(narration_duration * 25 - 1e-9) / 25,
                )
            synthetic_components.append(getattr(avatar_res, "adapter_id", "avatar"))

        if not is_not_used("video_generation"):
            prompt_art = self.store.put(
                tenant_id=tenant_id,
                job_id=job.id,
                data=json.dumps({"prompt": topic, "style": style.name}, indent=2).encode("utf-8"),
                media_type="application/json",
            )
            gen_res = self._run(
                C("video_gen"),
                request=VideoGenerationRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    prompt_ref=_as_ref(self.store.ref_dict(prompt_art.artifact_id)),
                    mode="text_to_video",
                    duration_s=6.0,
                    aspect_ratio="16:9",
                ),
                result_type=VideoGenerationResult,
            )
            gen_ref = _as_ref(self.store.ref_dict(gen_res.artifacts[0].artifact_id))
            assets["generated_video"] = gen_ref.model_dump(mode="json")
            media_meta[gen_ref.artifact_id] = {"duration_s": 6.0, "kind": "video"}
            synthetic_components.append(getattr(gen_res, "adapter_id", "video_generation"))
        elif any(s.get("visual_source") == "generated_video" for s in shots.get("scenes", [])):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "Shot plan requested AI video generation, but video_generation is disabled (not_used) in this production profile.",
            )

        if picture_model:
            pass  # they are made shot by shot in the picture step
        elif not is_not_used("image_generation"):
            prompt_art = self.store.put(
                tenant_id=tenant_id,
                job_id=job.id,
                data=json.dumps({"prompt": topic, "style": style.name}, indent=2).encode("utf-8"),
                media_type="application/json",
            )
            img_res = self._run(
                C("image_gen"),
                request=ImageGenerationRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    prompt_ref=_as_ref(self.store.ref_dict(prompt_art.artifact_id)),
                    aspect_ratio="16:9",
                ),
                result_type=ImageGenerationResult,
            )
            img_ref = _as_ref(self.store.ref_dict(img_res.artifacts[0].artifact_id))
            assets["generated_image"] = img_ref.model_dump(mode="json")
            media_meta[img_ref.artifact_id] = {"duration_s": 6.0, "kind": "photo"}
            synthetic_components.append(getattr(img_res, "adapter_id", "image_generation"))
        elif any(s.get("visual_source") == "generated_image" for s in shots.get("scenes", [])):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "Shot plan requested AI image generation, but image_generation is disabled (not_used) in this production profile.",
            )

        for ins in owner_inserts:
            m = ins["media"]
            assets.setdefault("owner_media", m)
            media_meta.setdefault(m["artifact_id"], insert_meta[m["artifact_id"]])

        if not is_not_used("music"):
            music_res = self._run(
                C("music"),
                request=MusicRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    duration_s=narration_duration + 1.0,
                    style=MUSIC_MOODS.get(str(brief.get("script_style") or ""), "neutral"),
                    ducking=True,
                ),
                result_type=MusicResult,
            )
            music_ref = _as_ref(self.store.ref_dict(music_res.artifacts[0].artifact_id))
            assets["music"] = music_ref.model_dump(mode="json")
            media_meta[music_ref.artifact_id] = {
                "duration_s": narration_duration + 1.0,
                "kind": "audio",
            }

        if not is_not_used("sfx"):
            self._run(
                C("sfx"),
                request=SfxRequest(
                    tenant_id=tenant_id, job_id=job.id, kind="whoosh", placement_s=0.0
                ),
                result_type=SfxResult,
            )

        if not is_not_used("captions"):
            captions_res = self._run(
                C("captions"),
                request=CaptionsRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    narration_ref=narration_ref,
                    word_timings_ref=timings_ref,
                    language=Lang(language),
                    mode="sidecar" if fmt == "long_form" else "burned",
                    aspect_ratio="16:9",
                ),
                result_type=CaptionsResult,
            )
            report.artifacts["captions"] = captions_res.artifacts[0].artifact_id
        report.timings["asset_production_s"] = round(time.monotonic() - t2, 2)

        # ledger: offline profile → zero-cost reservations that are RELEASED:
        # no provider is ever contacted, so nothing is ever SUBMITTED (§5.11:
        # internal release is not a refund — no charge existed).
        for provider in ("fixture_voice", "fixture_stock", "fixture_gen"):
            entry = ledger.estimate(
                tenant_id=tenant_id,
                job_id=job.id,
                provider_id=provider,
                estimated_minor=0,
                currency=targets.currency,
                idempotency_key=f"{job.id}:{provider}",
            )
            released = _release_fixture_entry(ledger, entry)
            released.evidence = "offline fixture — no provider involved, no charge"
            report.ledger_entries += 1

        # 7. edit plan + Approval 1 bundle --------------------------------------
        t3 = time.monotonic()
        target_duration = float(
            brief.get("target_duration_s")
            or (
                targets.long_target_duration_s
                if fmt == "long_form"
                else targets.shorts_target_duration_s
            )
        )
        last_caption_end = max((float(w["end_s"]) for w in word_timings), default=0.0)
        total_duration = effective_timeline_duration(
            target_duration,
            narration_duration,
            last_caption_end,
            float(getattr(targets, "spoken_duration_tolerance_pct", 0.15) or 0.15),
            # A presenter film made before the edit is only as long as the voice, so it has
            # no picture for a moment after the last word.
            0.0
            if assets.get("avatar")
            else calm_end_s(self.store.get_bytes(narration_ref.artifact_id)),
            (targets.shorts_max_duration_s, targets.long_max_duration_s),
        )
        # `model: script` at edit_planning switches the AI director on, with the script's model.
        bindings = self.resolved_bindings
        directed = bindings.get("edit_planning", {}).get("model") == "script"
        director = {"model": bindings.get("script_writing", {}).get("model")} if directed else None
        look = (fmt == "shorts" and style.shorts_captions) or style.captions
        drawn = look.style in CAPTION_TEMPLATES
        recent_changes = self._recent_changes(job)

        def plan_edit() -> ArtifactRef:
            plan_res = self._run(
                C("edit_planning"),
                request=EditPlanningRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    script_ref=script_ref,
                    shots_ref=shots_ref,
                    style_profile_hash=profile_hashes["style_profile"],
                    params={
                        "word_timings": word_timings,
                        "total_duration_s": total_duration,
                        **(
                            {
                                "available_stock_clips": [
                                    {
                                        "artifact_id": r.artifact_id,
                                        "duration_s": media_meta[r.artifact_id]["duration_s"],
                                    }
                                    for r in stock_refs
                                ]
                            }
                            if paced_stock
                            else {}
                        ),
                        "allow_stock_reuse": curated_reuse,
                        "visual_story": visual_story,
                        "require_scene_match": ranked_reuse,
                        # The part of each picture that must stay in view, for split screens.
                        "keep": {
                            c["scene_id"]: c["keep"]
                            for c in stock_clip_dicts
                            if c.get("scene_id") and c.get("keep")
                        },
                        "pacing": {
                            "min_shot_s": style.pacing.min_shot_s,
                            "max_shot_s": style.pacing.max_shot_s,
                            "punch_in_max_zoom": style.pacing.punch_in_max_zoom,
                        },
                        "recent_changes_s": recent_changes,
                        "gen_footage_max_s": targets.gen_footage_max_long_s
                        if fmt == "long_form"
                        else targets.gen_footage_max_short_s,
                        "owner_inserts": owner_inserts,
                        "insert_meta": insert_meta,
                        **({"director": director} if director else {}),
                        "captions": {
                            "mode": "sidecar" if fmt == "long_form" else "burned",
                            "language": language,
                        },
                        "audio": {
                            "ducking_db": style.music.ducking_db,
                            "loudness_lufs": targets.loudness_lufs,
                            "true_peak_dbtp": targets.true_peak_dbtp,
                        },
                        "style_profile_name": style.name,
                    },
                ),
                result_type=EditPlanningResult,
            )
            return _as_ref(self.store.ref_dict(plan_res.artifacts[0].artifact_id))

        # A film pays for the person's lips once, so it keeps the edit plan they were made for.
        paid_plan = self._plan_of_the_paid_lips(job) if person else None
        plan_fault = (
            self._fault_in_paid_plan(
                paid_plan,
                shots_ref=shots_ref,
                narration_ref=narration_ref,
                words=word_timings,
                total_duration_s=total_duration,
            )
            if paid_plan
            else ""
        )
        if paid_plan and not plan_fault:
            edit_plan_ref = _as_ref(paid_plan["edit_plan_ref"])
        else:
            edit_plan_ref = plan_edit()
        planned_ref = edit_plan_ref
        # A saved script may hold marks such as **; it stays as it is, or paid steps would run again.
        if opening_text := without_marks(str(script_dict.get("opening_text") or "")):
            edit_plan_ref = self._with_opening_text(job, report, edit_plan_ref, opening_text)
        report.artifacts["edit_plan"] = edit_plan_ref.artifact_id
        if person:
            # Only now the seconds are known in which the person is on screen.
            from vp.adapters.lipsync_person import lips_sent

            def note_plan() -> None:
                self._note_plan_of_the_lips(
                    job,
                    edit_plan_ref=planned_ref,
                    shots_ref=shots_ref,
                    narration_ref=narration_ref,
                    total_duration_s=total_duration,
                    recent_changes_s=recent_changes,
                )

            if not lips_sent(self.session, job.id):
                note_plan()
            try:
                person_ref = self._person_track(
                    C("avatar"),
                    brief=brief,
                    edit_plan_ref=edit_plan_ref,
                    split_portrait=split_portrait,
                    narration_ref=narration_ref,
                    timings_ref=timings_ref,
                    words=word_timings,
                    voice_s=narration_duration,
                    total_s=total_duration,
                    language=language,
                    fmt=fmt,
                )
            except PipelineFailure as exc:
                if not plan_fault:
                    raise
                raise PipelineFailure(
                    exc.failure_type,
                    f"The edit plan of the paid lips cannot be used: {plan_fault}. {exc.message}",
                    exc.detail,
                ) from exc
            if plan_fault:  # the new plan has the paid seconds, so it is the plan of these lips
                note_plan()
            assets["avatar"] = person_ref.model_dump(mode="json")
            report.artifacts["avatar"] = person_ref.artifact_id
            media_meta[person_ref.artifact_id] = {
                "duration_s": math.ceil(total_duration * 25 - 1e-6) / 25,
                "kind": "video",
                "narration_aligned": True,
                "fills_vertical": self._made_with(person_ref).get("fills_vertical") is True,
            }
            synthetic_components.append("presenter_person")
        timeline_version, parent_version = _next_timeline_revision(self.session, job.id)

        def build_timeline() -> Any:
            return self._run(
                C("timeline_building"),
                request=TimelineBuildingRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    edit_plan_ref=edit_plan_ref,
                    style_profile_hash=profile_hashes["style_profile"],
                    format=fmt,
                    params={
                        "assets": assets,
                        "media_meta": media_meta,
                        "timeline_id": new_id("tl"),
                        "timeline_version": timeline_version,
                        "parent_version": parent_version,
                        "style_transitions": list(style.transitions),
                        "transition_duration_s": 0.5,
                        "job_id": job.id,
                        "tenant_id": tenant_id,
                        "width": targets.long_width if fmt == "long_form" else targets.shorts_width,
                        "height": targets.long_height
                        if fmt == "long_form"
                        else targets.shorts_height,
                        "fps": targets.long_fps if fmt == "long_form" else targets.shorts_fps,
                        "language": language,
                        "narration_duration_s": narration_duration,
                        "total_duration_s": total_duration,
                        "word_timings": word_timings,
                        "captions_burned": fmt == "shorts"
                        or drawn
                        or look.style == "word_highlight",
                        "caption_style": look.style if drawn else "word_highlight",
                        "font_size_px": style.captions.font_size_px,
                        "font_asset": style.captions.font,
                        "color_look": style.color_look,
                    },
                ),
                result_type=TimelineBuildingResult,
            )

        timeline_res = build_timeline()
        if real_pixabay and visual_story and picture_direction_on():
            built = self.store.get_bytes(timeline_res.artifacts[0].artifact_id)
            better = self._last_look(
                C("last_look"),
                report=report,
                timeline=json.loads(built.decode("utf-8")),
                words=word_timings,
                scenes=ranked_scenes,
                stock_res=stock_res,
                stock_params=stock_params,
            )
            if better:
                stock_cands = [better.get(str(c.scene_id), c) for c in stock_cands]
                stock_refs = [_as_ref(c["clip"]) for c in stock_cands]
                stock_res = stock_res.model_copy(
                    update={"candidates": tuple(stock_cands), "artifacts": tuple(stock_refs)}
                )
                assets["stock_clips"] = [
                    _stock_clip_dict(ref, clip)
                    for ref, clip in zip(stock_refs, stock_cands, strict=True)
                ]
                assets["stock"] = assets["stock_clips"][0]
                for clip in better.values():
                    media_meta[clip.clip.artifact_id] = {
                        "duration_s": float(clip.duration_s or 6.0),
                        "kind": "video" if clip.clip.media_type.startswith("video/") else "photo",
                    }
                report.metrics["stock_selection"] = [
                    clip.model_dump(mode="json") for clip in stock_cands
                ]
                timeline_res = build_timeline()
        timeline_ref = _as_ref(self.store.ref_dict(timeline_res.artifacts[0].artifact_id))
        tl_hash = timeline_res.timeline_hash
        assert tl_hash is not None, "compiler produced no timeline hash"
        report.timeline_hash = tl_hash
        report.artifacts["timeline"] = timeline_ref.artifact_id
        self.session.add(
            TimelineVersionRow(
                id=new_id("tlv"),
                tenant_id=tenant_id,
                job_id=job.id,
                version=timeline_version,
                parent_version=parent_version,
                timeline_hash=tl_hash,
                content_json=Timeline.model_validate(
                    json.loads(self.store.get_bytes(timeline_ref.artifact_id).decode("utf-8"))
                ).model_dump(mode="json"),
            )
        )

        if any(c.provider == "made" for c in stock_cands):
            synthetic_components.append("made_pictures")
        return {
            "timeline_ref": timeline_ref,
            "tl_hash": tl_hash,
            "total_duration": total_duration,
            "assets": assets,
            "stock_res": stock_res,
            "synthetic_components": synthetic_components,
            "word_timings": word_timings,
            "narration_duration": narration_duration,
            "scenes_matching_own_query_count": getattr(
                timeline_res, "scenes_matching_own_query_count", None
            ),
            "total_stock_scenes_count": getattr(timeline_res, "total_stock_scenes_count", None),
        }

    def resume(
        self,
        job_id: str,
        *,
        auto_approve: bool = False,
        approver: str = "cli:auto",
        retry_edit: bool = False,
    ) -> PipelineReport:
        """Resume execution of a job paused at an approval gate."""
        job = self.session.get(Job, job_id)
        if job is None:
            return PipelineReport(
                job_id=job_id, status="failed", errors=[f"Job {job_id} not found"]
            )

        if job.state not in (
            "waiting_approval",
            "waiting_approval_1",
            "waiting_approval_2",
            "failed",
            "qc_rejected",
        ):
            return PipelineReport(
                job_id=job.id,
                status=job.state,
                errors=[f"Job {job_id} is in state '{job.state}', cannot be resumed."],
            )

        data = self._load_checkpoint(job_id)
        if "shots_ref" in data:
            # A job saved before this check existed must not be finished without the person.
            self._refuse_a_plan_without_the_person(
                data.get("brief") or {},
                StyleProfile.model_validate(data["style_profile"]),
                data["fmt"],
                data["render_shorts"],
                _as_ref(data["shots_ref"]),
            )
        if retry_edit:
            old_review = latest(self.session, job_id=job.id, kind="approval2")
            if not old_review or old_review.decision not in ("pending", "rejected"):
                return PipelineReport(
                    job_id=job.id,
                    status=job.state,
                    errors=["Edit retry requires a pending or rejected preview review."],
                )
            require_approved(
                self.session,
                job_id=job.id,
                kind="approval1",
                current_bundle_hash=canonical_hash(data["approval1_bundle"]),
            )
            self.store.objects.put(
                f"checkpoints/{job_id}.before_edit_retry_{new_id('rev')}.json",
                json.dumps(data).encode("utf-8"),
                "application/json",
            )
            prior = clip_ids_in_timeline(
                json.loads(
                    self.store.get_bytes(data["timeline_ref"]["artifact_id"]).decode("utf-8")
                )
                if isinstance(data.get("timeline_ref"), dict)
                and data["timeline_ref"].get("artifact_id")
                else {}
            )
            kept = [str(item) for item in data.get("excluded_pixabay_ids") or []]
            data["excluded_pixabay_ids"] = list(dict.fromkeys([*kept, *prior]))
            old_review.decision = "superseded"
            old_review.notes += (
                " | Superseded by explicit operator edit retry; prior preview retained."
            )
            for key in ("timeline_ref", "tl_hash", "approval2_bundle", "proxy_ref", "report_qc"):
                data.pop(key, None)
            self._save_checkpoint(job_id, data)
            job.state = "failed"
            self.session.flush()
        if job.state == "qc_rejected" and (
            data.get("timeline_ref") or latest(self.session, job_id=job.id, kind="approval2")
        ):
            return PipelineReport(
                job_id=job.id,
                status=job.state,
                errors=["Rejected approved-preview revisions require a new edit review."],
            )
        if "script_ref" not in data:
            brief = data.get("brief", {})
            style_profile = StyleProfile.model_validate(data["style_profile"])
            stack_name = data.get(
                "stack_profile_name", job.stack_profile or "baseline_external_disabled"
            )
            profile_path = _config_dir() / "profiles" / f"{stack_name}.yaml"
            if "stack_profile_data" in data:
                stack_doc = StackProfileDocument.model_validate(data["stack_profile_data"])
            elif profile_path.exists():
                stack_doc = load_stack_profile(profile_path)
            else:
                stack_doc = load_stack_profile(
                    _config_dir() / "profiles" / "baseline_external_disabled.yaml"
                )
            return self.run(
                brief=brief,
                owner_inserts=data.get("owner_inserts", []),
                style=style_profile,
                auto_approve=auto_approve,
                approver=approver,
                render_shorts=data.get("render_shorts", True),
                stack_profile=stack_doc,
                existing_job_id=job.id,
                stock_curation=data.get("stock_curation"),
            )
        stack_name = data.get(
            "stack_profile_name", job.stack_profile or "baseline_external_disabled"
        )
        profile_path = _config_dir() / "profiles" / f"{stack_name}.yaml"
        if "stack_profile_data" in data:
            stack_doc = StackProfileDocument.model_validate(data["stack_profile_data"])
        elif profile_path.exists():
            stack_doc = load_stack_profile(profile_path)
        else:
            stack_doc = load_stack_profile(
                _config_dir() / "profiles" / "baseline_external_disabled.yaml"
            )
        self.current_stack_profile = stack_doc
        self.resolved_bindings = (
            validate_profile(stack_doc, self.registry, production=True) if stack_doc else {}
        )

        tenant_id = data["tenant_id"]
        fmt = data["fmt"]
        language = data["language"]
        style = StyleProfile.model_validate(data["style_profile"])
        targets = resolve_targets(
            _targets_document(),
            fmt=fmt,
            tenant_id=tenant_id,
            job_overrides=(data.get("brief") or {}).get("target_overrides"),
        )
        ledger = LedgerService(self.session, targets, job_id=job.id)
        profile_hashes = data["profile_hashes"]
        render_shorts = data["render_shorts"]
        script_ref = _as_ref(data["script_ref"])
        t_all = data.get("t_all", time.monotonic())

        report = PipelineReport(
            job_id=job.id,
            status="delivered_dry_run",
            format=fmt,
            language=language,
            timeline_hash=data.get("tl_hash", ""),
            artifacts=dict(data.get("report_artifacts", {})),
            timings=dict(data.get("report_timings", {})),
            qc=dict(data.get("report_qc", {})),
        )

        if job.state in ("waiting_approval", "waiting_approval_1") or (
            job.state in ("failed", "qc_rejected") and not data.get("timeline_ref")
        ):
            apr1 = latest(self.session, job_id=job.id, kind="approval1")
            if not apr1 or apr1.decision != "approved":
                report.status = "waiting_approval"
                report.approvals["approval1"] = apr1.id if apr1 else ""
                report.errors.append(
                    f"Job {job.id} approval1 is {apr1.decision if apr1 else 'missing'}, not approved. "
                    f"Run 'vp approve {job.id} approval1' before resuming."
                )
                return report

            require_approved(
                self.session,
                job_id=job.id,
                kind="approval1",
                current_bundle_hash=canonical_hash(data["approval1_bundle"]),
            )
            report.approvals["approval1"] = apr1.id

            job.state = "running"
            self.session.flush()

            try:
                rep_mid = self._run_step5_to_7(
                    job=job,
                    report=report,
                    tenant_id=tenant_id,
                    profile_hashes=profile_hashes,
                    script_ref=script_ref,
                    shots_ref=_as_ref(data["shots_ref"]),
                    language=language,
                    fmt=fmt,
                    style=style,
                    targets=targets,
                    brief=data.get("brief", {}),
                    owner_inserts=data.get("owner_inserts", []),
                    t1=data.get("t1", time.monotonic()),
                    stock_curation=data.get("stock_curation"),
                    excluded_clip_ids=list(data.get("excluded_pixabay_ids") or []),
                )
                timeline_ref = rep_mid["timeline_ref"]
                tl_hash = rep_mid["tl_hash"]
                total_duration = rep_mid["total_duration"]
                assets = rep_mid["assets"]
                stock_res = rep_mid["stock_res"]
                synthetic_components = rep_mid["synthetic_components"]
                word_timings = rep_mid["word_timings"]

                rep8 = self._run_step8(
                    job=job,
                    report=report,
                    tenant_id=tenant_id,
                    timeline_ref=timeline_ref,
                    tl_hash=tl_hash,
                    fmt=fmt,
                    language=language,
                    style=style,
                    targets=targets,
                    total_duration=total_duration,
                    assets=assets,
                    owner_inserts=data.get("owner_inserts", []),
                    stock_res=stock_res,
                    brief=data.get("brief", {}),
                    synthetic_components=synthetic_components,
                    word_timings=word_timings,
                    profile_hashes=profile_hashes,
                    auto_approve=auto_approve,
                    approver=approver,
                    checkpoint_data=data,
                    scenes_matching_own_query_count=rep_mid.get("scenes_matching_own_query_count"),
                    total_stock_scenes_count=rep_mid.get("total_stock_scenes_count"),
                )
                if rep8.status == "waiting_approval":
                    return rep8

                t4 = rep8.timings.get("proxy_start_t4", time.monotonic())
                publishing_blocked = rep8.qc.get("policy", {}).get("publishing_blocked", False)
            except Exception as exc:
                failed_stage = getattr(self, "_current_stage", "unknown")
                self._record_job_failure(
                    job.id,
                    stage=failed_stage,
                    exc=exc,
                    tenant_id=tenant_id,
                    brief=data.get("brief"),
                    style=style,
                    stack_profile=stack_doc,
                    render_shorts=render_shorts,
                )
                raise
        else:
            timeline_ref = _as_ref(data["timeline_ref"])
            tl_hash = data["tl_hash"]
            total_duration = data["total_duration"]
            synthetic_components = data.get("synthetic_components", [])
            word_timings = data.get("word_timings", [])

            apr2 = latest(self.session, job_id=job.id, kind="approval2")
            if not apr2 or apr2.decision != "approved":
                report.status = "waiting_approval"
                report.approvals["approval2"] = apr2.id if apr2 else ""
                report.errors.append(
                    f"Job {job.id} approval2 is {apr2.decision if apr2 else 'missing'}, not approved. "
                    f"Run 'vp approve {job.id} approval2' before resuming."
                )
                return report

            require_approved(
                self.session,
                job_id=job.id,
                kind="approval2",
                current_bundle_hash=canonical_hash(data["approval2_bundle"]),
            )
            report.approvals["approval2"] = apr2.id
            job.state = "running"
            self.session.flush()
            t4 = data.get("proxy_start_t4", time.monotonic())
            publishing_blocked = data.get("publishing_blocked", False)
            if publishing_blocked:
                job.state = "qc_rejected"
                self.session.flush()
                try:
                    from vp.providers.http import finish_run_approval

                    finish_run_approval(job.id)
                except Exception:
                    pass
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    "Policy QC failure: commercial clearance or synthetic disclosure unverified; rendering blocked (§5.12, NF02)",
                    {"qc": report.qc},
                )

        try:
            return self._run_step9_to_11(
                job=job,
                report=report,
                tenant_id=tenant_id,
                timeline_ref=timeline_ref,
                fmt=fmt,
                language=language,
                style=style,
                targets=targets,
                total_duration=total_duration,
                render_shorts=render_shorts,
                publishing_blocked=publishing_blocked,
                script_ref=script_ref,
                synthetic_components=synthetic_components,
                word_timings=word_timings,
                profile_hashes=profile_hashes,
                t_all=t_all,
                t4=t4,
                brief=data.get("brief"),
            )
        except Exception as exc:
            failed_stage = getattr(self, "_current_stage", "unknown")
            self._record_job_failure(
                job.id,
                stage=failed_stage,
                exc=exc,
                tenant_id=tenant_id,
                brief=data.get("brief"),
                style=style,
                stack_profile=stack_doc,
                render_shorts=render_shorts,
            )
            raise

    def _segments(self, script_ref: ArtifactRef) -> list[dict[str, Any]]:
        payload = json.loads(self.store.get_bytes(script_ref.artifact_id).decode("utf-8"))
        return list(payload.get("segments") or [])

    def _saved_script(self, payload: dict[str, Any], job: Job) -> ArtifactRef:
        row = self.store.put(
            tenant_id=job.tenant_id,
            job_id=job.id,
            data=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/json; charset=utf-8",
            adapter_id="offline_pipeline",
            adapter_version="1.0.0",
            exact_params={"job_id": job.id, "without_refused": True},
        )
        return _as_ref(self.store.ref_dict(row.artifact_id))

    def _checked(
        self,
        script_ref: ArtifactRef,
        least: int,
        check: Callable[[ArtifactRef, int], Any],
        attempt: int,
        job: Job,
        never: set[str],
    ) -> _CheckedScript:
        """Check a rewritten script whole, cut what is refused, and check the rest again.

        Every sentence has then passed the fact check in the words that will be spoken. What
        was refused before (``never``) is taken out first and does not get a second chance.
        """
        from vp.providers.ollama import drop_unsupported_clauses

        payload = json.loads(self.store.get_bytes(script_ref.artifact_id).decode("utf-8"))
        written = list(payload.get("segments") or [])
        segments = without_refused(written, never)
        if segments != written:
            script_ref = self._saved_script({**payload, "segments": segments}, job)
        result = check(script_ref, attempt)
        left = _refused(result)
        dropped = [str(getattr(claim, "statement", "") or "") for claim in left]
        if left:
            never |= refused_sentences(segments, left)
            segments = without_refused(drop_unsupported_clauses(segments, left), never)
            if segments and spoken_length(segments) >= least:
                script_ref = self._saved_script({**payload, "segments": segments}, job)
                result = check(script_ref, attempt + 1)
                left = _refused(result)
                dropped += [str(getattr(claim, "statement", "") or "") for claim in left]
        return _CheckedScript(script_ref, result, segments, dropped, left)

    def _lengthen_after_cutting(
        self,
        segments: list[dict[str, Any]],
        refused: list[str],
        limits: tuple[int, int, int],
        *,
        write: Callable[[str], Any],
        check: Callable[[ArtifactRef, int], Any],
        job: Job,
        never: set[str],
    ) -> _CheckedScript:
        """One more try at a script that became too short, or a stop before the voice is paid."""
        from vp.providers.ollama import script_json_for_repair

        least, needed, most = limits
        had = spoken_length(segments)
        _emit("script_too_short", f"{had} characters left, {least} needed; one more try")
        written = write(
            f"The fact check refused sentences and they were removed. {had} characters are left, "
            f"and the video needs {least} to {most} (target {needed}). "
            "Edit the current script; do not start from scratch. Keep every sentence that is there. "
            "Add only what the saved sources say in so many words, and cite the source of each new "
            "sentence. Do not add a name, number, place or consequence that no source states. "
            f"Never bring these back in any wording: {'; '.join(refused)}. "
            f"Current script JSON:\n{script_json_for_repair(segments)}"
        )
        longer = self._checked(_first_ref(self.store, written), least, check, 3, job, never)
        length = spoken_length(longer.segments)
        if length < least:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"SCRIPT_TOO_SHORT: {length} characters are left after the fact "
                f"check, and the video needs at least {least}. One more try did not help. "
                "The voice was not recorded and not paid.",
                {"code": "SCRIPT_TOO_SHORT", "characters": length, "least": least},
            )
        if longer.left:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "EVIDENCE_UNVERIFIED: the script was too short after refused sentences were "
                f"removed, and the longer one still has {len(longer.left)} unsupported claim(s).",
                {"code": "EVIDENCE_UNVERIFIED", "unsupported_count": len(longer.left)},
            )
        return longer

    def _improve_after_no(
        self,
        script_ref: ArtifactRef,
        review: Any,
        *,
        topic: str,
        limits: tuple[int, int, int],
        write: Callable[[str], Any],
        check: Callable[[ArtifactRef, int], Any],
        review_again: Callable[[ArtifactRef, ArtifactRef], Any],
        job: Job,
        never: set[str],
    ) -> tuple[ArtifactRef, Any, Any] | None:
        """The editor said no: give the reasons to the writer, at most IMPROVE_ROUNDS times.

        The same editor reads the new script, after the fact check has passed all of it. A
        draft that is refused, too short, too long or unchanged never reaches the editor.
        None means that no draft got that far, and the first no stands. A spending limit or an
        unclear payment stops the run as always.
        """
        from vp.providers.ollama import script_json_for_repair

        least, _target, most = limits
        best: tuple[ArtifactRef, Any, Any] | None = None
        refused: list[str] = []
        problem = ""
        for turn in range(IMPROVE_ROUNDS):
            reasons = [str(r) for r in (review.reasons or review.issues)]
            _emit("script_review", f"the editor said no ({turn + 1}): {'; '.join(reasons)}")
            segments = self._segments(script_ref)
            note = improvement_note(
                topic=topic,
                reasons=reasons,
                scores=review.rubric_scores,
                refused=refused,
                limits=limits,
                script_json=script_json_for_repair(segments),
                problem=problem,
            )
            try:
                written = _first_ref(self.store, write(note))
                found = self._checked(written, least, check, 5 + 2 * turn, job, never)
            except PipelineFailure as exc:
                if exc.failure_type != FailureType.INTEGRITY_FAILED:
                    raise
                problem = exc.message[:300]
                continue
            refused += [text for text in found.dropped if text not in refused]
            length = spoken_length(found.segments)
            if found.left or not found.segments:
                problem = "the fact check refused it"
            elif length < least:
                problem = f"it had {length} characters after the fact check, {least} are needed"
            elif most and length > most:
                problem = f"it had {length} characters, at most {most} fit"
            elif [seg.get("text") for seg in found.segments] == [s.get("text") for s in segments]:
                problem = "nothing was changed"
            else:
                problem = ""
                script_ref = found.ref
                review = review_again(script_ref, found.result.artifacts[0])
                best = (script_ref, found.result, review)
                if review.approved:
                    break
        return best

    def _record_job_failure(
        self,
        job_id: str,
        stage: str,
        exc: Exception,
        tenant_id: str = TENANT_ID,
        brief: dict[str, Any] | None = None,
        style: StyleProfile | None = None,
        stack_profile: StackProfileDocument | None = None,
        render_shorts: bool = True,
    ) -> None:
        job = self.session.get(Job, job_id)
        if job is not None and job.state != "qc_rejected":
            job.state = "failed"

        fail_type = exc.failure_type.value if isinstance(exc, PipelineFailure) else "FATAL"
        err_msg = str(exc)

        fail_data: dict[str, Any] = {
            "tenant_id": tenant_id,
            "failed_stage": stage,
            "failure_type": fail_type,
            "error": err_msg,
            "status": "failed",
            "render_shorts": render_shorts,
        }
        if brief is not None:
            fail_data["brief"] = brief
        if style is not None:
            fail_data["style_profile"] = style.model_dump(mode="json")
            fail_data["style_name"] = style.name
        if stack_profile is not None:
            fail_data["stack_profile_name"] = stack_profile.name
            fail_data["stack_profile_data"] = stack_profile.model_dump(mode="json")

        try:
            ckpt = self._load_checkpoint(job_id)
            ckpt.update(fail_data)
            self._save_checkpoint(job_id, ckpt)
        except Exception:
            self._save_checkpoint(job_id, fail_data)

        self.session.commit()

    def _save_checkpoint(self, job_id: str, data: dict[str, Any]) -> None:
        def _json_default(o: Any) -> Any:
            if hasattr(o, "model_dump"):
                return o.model_dump(mode="json")
            if hasattr(o, "__dict__"):
                return o.__dict__
            return str(o)

        self.store.objects.put(
            f"checkpoints/{job_id}.json",
            json.dumps(data, default=_json_default).encode("utf-8"),
            "application/json",
        )

    def _load_checkpoint(self, job_id: str) -> dict[str, Any]:
        raw = self.store.objects.get(f"checkpoints/{job_id}.json")
        loaded = json.loads(raw.decode("utf-8"))
        return dict(loaded) if isinstance(loaded, dict) else {}

    def _run_step8(
        self,
        *,
        job: Job,
        report: PipelineReport,
        tenant_id: str,
        timeline_ref: ArtifactRef,
        tl_hash: str,
        fmt: str,
        language: str,
        style: StyleProfile,
        targets: Any,
        total_duration: float,
        assets: dict[str, Any],
        owner_inserts: list[dict[str, Any]],
        stock_res: Any,
        brief: dict[str, Any],
        synthetic_components: list[str],
        word_timings: list[dict[str, Any]] | tuple[()] = (),
        profile_hashes: dict[str, str],
        auto_approve: bool,
        approver: str,
        checkpoint_data: dict[str, Any] | None = None,
        scenes_matching_own_query_count: int | None = None,
        total_stock_scenes_count: int | None = None,
    ) -> PipelineReport:
        def c_ctx(stage: str) -> StageContext:
            return self._ctx(tenant_id, job.id, stage, profile_hashes)

        t4 = time.monotonic()
        proxy_res = self._render(
            c_ctx("render_proxy"), tenant_id, job.id, timeline_ref, preset="proxy", fmt=fmt
        )
        proxy_ref = _as_ref(self.store.ref_dict(proxy_res.artifacts[0].artifact_id))
        report.artifacts["proxy"] = proxy_ref.artifact_id

        qc_res = self._run(
            c_ctx("technical_qc_proxy"),
            adapter_id="ffmpeg_technical_qc",
            request=QCRequest(
                capability=Capability.TECHNICAL_QC,
                tenant_id=tenant_id,
                job_id=job.id,
                subject_ref=proxy_ref,
                timeline_ref=timeline_ref,
                checks=(
                    f"width:{targets.proxy_width}",
                    f"height:{targets.proxy_height}",
                    f"min_duration:{max(1.0, total_duration - 1.0)}",
                    f"max_duration:{total_duration + 1.0}",
                    "has_audio:true",
                    "stream_duration_match",
                    f"loudness_lufs:{targets.loudness_lufs}",
                    f"true_peak_dbtp:{targets.true_peak_dbtp}",
                ),
                params={"recent_changes_s": self._recent_changes(job, planned=True)},
            ),
            result_type=QCResult,
        )
        report.qc["proxy_technical"] = _qc_summary(qc_res)

        edit_qc = self._run(
            c_ctx("edit_qc"),
            request=QCRequest(
                capability=Capability.EDIT_QC,
                tenant_id=tenant_id,
                job_id=job.id,
                subject_ref=timeline_ref,
                checks=(),
                params={
                    "max_shot_s": style.pacing.max_shot_s,
                    "min_reuse_distance_s": float(brief.get("min_reuse_distance_s", 0.0)),
                },
            ),
            result_type=QCResult,
        )
        report.qc["edit"] = _qc_summary(edit_qc)
        direction = self._direction(report)
        if direction and not direction["used"]:
            report.qc["edit"]["checks"].append(
                {
                    "check": "ai_director",
                    "passed": True,
                    "warning": True,
                    "message": f"the automatic edit was used: {direction['reason']}",
                }
            )
        self._tell_what_is_missing(report, timeline_ref)

        job_components = self._collect_job_components(tenant_id, assets, owner_inserts, stock_res)
        if "synthetic_disclosure" in brief:
            disclosure_acknowledged = bool(brief["synthetic_disclosure"])
        elif "disclosure_acknowledged" in brief:
            disclosure_acknowledged = bool(brief["disclosure_acknowledged"])
        elif "disclose_synthetic" in brief:
            disclosure_acknowledged = bool(brief["disclose_synthetic"])
        else:
            disclosure_acknowledged = bool(
                getattr(getattr(self, "current_stack_profile", None), "synthetic_disclosure", False)
            )
        policy_res = self._run(
            c_ctx("policy_qc"),
            request=QCRequest(
                capability=Capability.POLICY_QC,
                tenant_id=tenant_id,
                job_id=job.id,
                subject_ref=timeline_ref,
                checks=(),
                params={
                    "components": job_components,
                    "rights": job_components,
                    "synthetic_components": synthetic_components,
                    "disclosure_acknowledged": disclosure_acknowledged,
                },
            ),
            result_type=QCResult,
        )
        report.qc["policy"] = _qc_summary(policy_res)
        publishing_blocked = policy_res.overall != "pass"
        report.qc["policy"]["publishing_blocked"] = publishing_blocked

        qc_failures: list[str] = []
        if qc_res.overall != "pass":
            qc_failures.append(f"proxy_technical: {qc_res.overall}")
        if edit_qc.overall != "pass":
            qc_failures.append(f"edit_qc: {edit_qc.overall}")

        if qc_failures:
            job.state = "qc_rejected"
            self.session.flush()
            edit_failed = [
                c for c in report.qc.get("edit", {}).get("checks", []) if not c.get("passed")
            ]
            proxy_failed = [
                c
                for c in report.qc.get("proxy_technical", {}).get("checks", [])
                if not c.get("passed")
            ]
            paid = (
                " The lips of the person are paid, so this film keeps its edit plan. If the plan is "
                "the cause, another one may need new lips: that is the owner's decision."
                if self._plan_of_the_paid_lips(job)
                else ""
            )
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"Quality gate blocked: {', '.join(qc_failures)} (edit: {edit_failed}, proxy: {proxy_failed}){paid}",
                {"qc": report.qc},
            )

        distinct_clips_count = 0
        tl_data: dict[str, Any] = {}
        try:
            tl_data = json.loads(self.store.get_bytes(timeline_ref.artifact_id).decode("utf-8"))
            if isinstance(tl_data, dict):
                v_clips = tl_data.get("video_clips") or []
                distinct_aids = set()
                for c in v_clips:
                    if isinstance(c, dict):
                        art = c.get("artifact")
                        if isinstance(art, dict) and "artifact_id" in art:
                            distinct_aids.add(art["artifact_id"])
                        elif hasattr(art, "artifact_id"):
                            distinct_aids.add(getattr(art, "artifact_id", None))
                distinct_clips_count = len(distinct_aids)
        except Exception:
            pass

        stock_clips_info: list[dict[str, Any]] = []
        if hasattr(stock_res, "candidates") and stock_res.candidates:
            for cand in stock_res.candidates:
                page_url = getattr(cand, "source_page_url", None) or ""
                lic = getattr(cand, "licence_type", None) or getattr(
                    cand, "license", "Pixabay License"
                )
                stock_clips_info.append(
                    {
                        "source_page_url": page_url,
                        "licence": lic,
                        "licence_type": lic,
                        "scene_id": getattr(cand, "scene_id", None) or "",
                        "subject": getattr(cand, "subject", None) or "",
                        "grade": getattr(cand, "grade", None) or "",
                    }
                )
        from vp.visual_story import visual_story_rows

        story_rows, no_repeats = visual_story_rows(tl_data)

        proxy_path = ""
        if hasattr(self.store, "store") and hasattr(self.store.store, "_path"):
            try:
                p = self.store.store._path(proxy_ref.object_key)
                if p.exists():
                    proxy_path = str(p.resolve())
            except Exception:
                pass
        if not proxy_path:
            proxies_dir = self.paths.work_dir / "proxies"
            proxies_dir.mkdir(parents=True, exist_ok=True)
            p = proxies_dir / f"{job.id}_proxy.mp4"
            try:
                proxy_bytes = self.store.get_bytes(proxy_ref.artifact_id)
                p.write_bytes(proxy_bytes)
                proxy_path = str(p.resolve())
            except Exception:
                pass

        portrait_preview = None
        if getattr(style, "portrait_layout", "full_frame") == "presenter_top":
            derived_res = self._run(
                c_ctx("reframing"),
                request=ReframingRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    timeline_ref=timeline_ref,
                    source_aspect="16:9",
                    target_aspect="9:16",
                    style_profile=style.model_dump(),
                    params={"presenter_ref": assets.get("avatar")},
                ),
                result_type=ReframingResult,
            )
            portrait_ref = _as_ref(self.store.ref_dict(derived_res.artifacts[0].artifact_id))
            report.artifacts["portrait_timeline"] = portrait_ref.artifact_id
            preview_res = self._render(
                c_ctx("render_portrait_proxy"),
                tenant_id,
                job.id,
                portrait_ref,
                preset="proxy",
                fmt="shorts",
            )
            portrait_preview = self.store.ref_dict(preview_res.artifacts[0].artifact_id)
            report.artifacts["portrait_proxy"] = portrait_preview["artifact_id"]

        approval2_bundle = {
            "kind": "approval2",
            "job_id": job.id,
            "timeline_hash": tl_hash,
            "proxy_artifact": proxy_ref.model_dump(mode="json"),
            "proxy_path": str(proxy_path),
            "portrait_proxy_artifact": portrait_preview,
            "distinct_clips_count": distinct_clips_count,
            "scenes_matching_own_query_count": scenes_matching_own_query_count,
            "total_stock_scenes_count": total_stock_scenes_count,
            "qc": {
                "proxy": report.qc.get("proxy_technical"),
                "edit": report.qc.get("edit"),
                "policy": report.qc.get("policy"),
                **({"voice": report.qc["voice"]} if "voice" in report.qc else {}),
            },
            "stock_clips": stock_clips_info,
            "visual_story": story_rows,
            **({"direction": direction} if direction else {}),
            "no_repeated_source_ids": no_repeats,
            "stock_reuse_override": any(
                c.get("visual_intent", {}).get("reuse_override")
                for c in tl_data.get("video_clips", [])
            ),
            "publishing_blocked": publishing_blocked,
        }
        apr2 = create_approval(
            self.session,
            tenant_id=tenant_id,
            job_id=job.id,
            kind="approval2",
            bundle=approval2_bundle,
        )
        if publishing_blocked:
            decide(
                self.session,
                approval_id=apr2.id,
                decision="rejected",
                decided_by=approver,
                approver_role=POLICY_CHECK,
                notes="Publishing blocked: policy QC commercial clearance or disclosure failed",
                bundle_hash=apr2.required_config_hash,
            )
            report.approvals["approval2"] = apr2.id
            job.state = "qc_rejected"
            self.session.flush()
            try:
                from vp.providers.http import finish_run_approval

                finish_run_approval(job.id)
            except Exception:
                pass
            failed_checks = [
                c for c in report.qc.get("policy", {}).get("checks", []) if not c.get("passed")
            ]
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"Policy QC failure: commercial clearance or synthetic disclosure unverified ({failed_checks})",
                {"qc": report.qc},
            )
        elif auto_approve:
            _refuse_auto_approve_on_real_job(self.session, job)
            decide(
                self.session,
                approval_id=apr2.id,
                decision="approved",
                decided_by=approver,
                approver_role=AUTOMATIC_TEST,
                notes=f"approval2 approved automatically ({_automatic_note(self.session, job)})",
                bundle_hash=apr2.required_config_hash,
            )
            require_approved(
                self.session,
                job_id=job.id,
                kind="approval2",
                current_bundle_hash=canonical_hash(approval2_bundle),
            )
            report.approvals["approval2"] = apr2.id
        else:
            if checkpoint_data is None:
                checkpoint_data = self._load_checkpoint(job.id)
            checkpoint_data["timeline_ref"] = timeline_ref.model_dump(mode="json")
            checkpoint_data["tl_hash"] = tl_hash
            checkpoint_data["total_duration"] = total_duration
            checkpoint_data["synthetic_components"] = synthetic_components
            checkpoint_data["word_timings"] = word_timings
            checkpoint_data["proxy_ref"] = proxy_ref.model_dump(mode="json")
            checkpoint_data["report_artifacts"] = report.artifacts
            checkpoint_data["report_timings"] = report.timings
            checkpoint_data["report_qc"] = report.qc
            checkpoint_data["publishing_blocked"] = publishing_blocked
            checkpoint_data["scenes_matching_own_query_count"] = scenes_matching_own_query_count
            checkpoint_data["total_stock_scenes_count"] = total_stock_scenes_count
            checkpoint_data["approval2_bundle"] = approval2_bundle
            checkpoint_data["proxy_start_t4"] = t4
            self._save_checkpoint(job.id, checkpoint_data)
            job.state = "waiting_approval_2"
            self.session.commit()
            report.status = "waiting_approval"
            report.approvals["approval2"] = apr2.id
            report.errors.append(
                f"Paused at Approval 2: proxy and QC ready for human review. "
                f"Run 'vp approve {job.id} approval2' then 'vp resume {job.id}'."
            )
            return report

        report.timings["proxy_start_t4"] = t4
        return report

    def _run_step9_to_11(
        self,
        *,
        job: Job,
        report: PipelineReport,
        tenant_id: str,
        timeline_ref: ArtifactRef,
        fmt: str,
        language: str,
        style: StyleProfile,
        targets: Any,
        total_duration: float,
        render_shorts: bool,
        publishing_blocked: bool,
        script_ref: ArtifactRef,
        synthetic_components: list[str],
        word_timings: list[dict[str, Any]],
        profile_hashes: dict[str, str],
        t_all: float,
        t4: float,
        brief: dict[str, Any] | None = None,
        brief_ref: ArtifactRef | None = None,
    ) -> PipelineReport:
        def c_ctx(stage: str) -> StageContext:
            return self._ctx(tenant_id, job.id, stage, profile_hashes)

        master_res = self._render(
            c_ctx("render_master"), tenant_id, job.id, timeline_ref, preset="master", fmt=fmt
        )
        master_ref = _as_ref(self.store.ref_dict(master_res.artifacts[0].artifact_id))
        report.artifacts["master"] = master_ref.artifact_id
        report.timings["proxy_to_master_s"] = round(time.monotonic() - t4, 2)

        self._tell_what_is_missing(report, timeline_ref)  # also when the job was resumed here

        # Technical QC on master render (§5.12, F07)
        master_w = targets.shorts_width if fmt == "shorts" else targets.long_width
        master_h = targets.shorts_height if fmt == "shorts" else targets.long_height
        master_qc_res = self._run(
            c_ctx("technical_qc_master"),
            request=QCRequest(
                capability=Capability.TECHNICAL_QC,
                tenant_id=tenant_id,
                job_id=job.id,
                subject_ref=master_ref,
                timeline_ref=timeline_ref,
                checks=(
                    f"width:{master_w}",
                    f"height:{master_h}",
                    f"min_duration:{max(1.0, total_duration - 1.0)}",
                    "has_audio:true",
                    "stream_duration_match",
                    f"loudness_lufs:{targets.loudness_lufs}",
                    f"true_peak_dbtp:{targets.true_peak_dbtp}",
                ),
                params={"recent_changes_s": self._recent_changes(job, planned=True)},
            ),
            result_type=QCResult,
        )
        report.qc["master_technical"] = _qc_summary(master_qc_res)
        if master_qc_res.overall != "pass":
            job.state = "qc_rejected"
            self.session.flush()
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED,
                f"Master technical QC failed: {master_qc_res.overall}",
                {"qc": report.qc},
            )

        if render_shorts and fmt == "long_form":
            if "portrait_timeline" in report.artifacts:
                v_tl_ref = _as_ref(self.store.ref_dict(report.artifacts["portrait_timeline"]))
            else:
                reframing_res = self._run(
                    c_ctx("reframing"),
                    request=ReframingRequest(
                        tenant_id=tenant_id,
                        job_id=job.id,
                        timeline_ref=timeline_ref,
                        source_aspect="16:9",
                        target_aspect="9:16",
                        style_profile=style.model_dump() if style else None,
                        params={
                            "presenter_ref": (
                                self.store.ref_dict(report.artifacts["avatar"])
                                if "avatar" in report.artifacts
                                else None
                            )
                        },
                    ),
                    result_type=ReframingResult,
                )
                v_tl_ref = _as_ref(self.store.ref_dict(reframing_res.artifacts[0].artifact_id))
            self._tell_what_is_missing(report, v_tl_ref)
            v_res = self._render(
                c_ctx("render_vertical"), tenant_id, job.id, v_tl_ref, preset="master", fmt="shorts"
            )
            v_ref = _as_ref(self.store.ref_dict(v_res.artifacts[0].artifact_id))
            report.artifacts["vertical"] = v_ref.artifact_id

            # Technical QC on vertical render (9:16) (§5.12, F07)
            vertical_qc_res = self._run(
                c_ctx("technical_qc_vertical"),
                request=QCRequest(
                    capability=Capability.TECHNICAL_QC,
                    tenant_id=tenant_id,
                    job_id=job.id,
                    subject_ref=v_ref,
                    timeline_ref=v_tl_ref,
                    checks=(
                        f"width:{targets.shorts_width}",
                        f"height:{targets.shorts_height}",
                        f"min_duration:{max(1.0, total_duration - 1.0)}",
                        "has_audio:true",
                        "stream_duration_match",
                        f"loudness_lufs:{targets.loudness_lufs}",
                        f"true_peak_dbtp:{targets.true_peak_dbtp}",
                    ),
                    params={"recent_changes_s": self._recent_changes(job, planned=True)},
                ),
                result_type=QCResult,
            )
            report.qc["vertical_technical"] = _qc_summary(vertical_qc_res)
            if vertical_qc_res.overall != "pass":
                job.state = "qc_rejected"
                self.session.flush()
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    f"Vertical technical QC failed: {vertical_qc_res.overall} - checks: {[c.model_dump() for c in vertical_qc_res.checks if not c.passed]}",
                    {"qc": report.qc},
                )

        # 10. metadata + dry-run publishing ---------------------------------------
        if not publishing_blocked:
            b_data = brief or {}
            topic_str = str(b_data.get("topic") or getattr(job, "title", "") or "")
            meta_res = self._run(
                c_ctx("metadata"),
                request=MetadataRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    script_ref=script_ref,
                    timeline_ref=timeline_ref,
                    language=Lang(language),
                    topic=topic_str,
                    brief_ref=brief_ref,
                ),
                result_type=MetadataResult,
            )
            metadata_ref = self._with_library_credit(
                job, _as_ref(self.store.ref_dict(meta_res.artifacts[0].artifact_id)), timeline_ref
            )
            captions_ref = (
                _as_ref(self.store.ref_dict(report.artifacts["captions"]))
                if "captions" in report.artifacts
                else None
            )
            vertical_ref = (
                _as_ref(self.store.ref_dict(report.artifacts["vertical"]))
                if "vertical" in report.artifacts
                else None
            )
            pub_binding = getattr(self, "resolved_bindings", {}).get("publishing", {})
            pub_adapter = pub_binding.get("adapter", "dry_run_publisher")
            is_dry = pub_adapter == "dry_run_publisher"
            if not is_dry:
                # A real upload needs both approvals from the owner; a developer's
                # test approval or an automatic one can never publish.
                try:
                    require_owner_approvals_for_publish(self.session, job.id)
                except ApprovalError as exc:
                    raise PipelineFailure(FailureType.POLICY_BLOCKED, str(exc)) from exc
            elif not owner_approved(self.session, job.id):
                note = "TEST approvals: dry run only; this job can never be published"
                if note not in report.warnings:
                    report.warnings.append(note)
            pub_res = self._run(
                c_ctx("publish_dry_run" if is_dry else "publish"),
                request=PublishRequest(
                    tenant_id=tenant_id,
                    job_id=job.id,
                    video_ref=master_ref,
                    metadata_ref=metadata_ref,
                    captions_ref=captions_ref,
                    vertical_video_ref=vertical_ref,
                    visibility="private",
                    dry_run=is_dry,
                    contains_synthetic_media=bool(synthetic_components),
                    strict_checks=bool(b_data.get("strict_checks", True)),
                ),
                result_type=PublishResult,
            )
            assert pub_res.artifacts, "publisher produced no record"
            report.artifacts["publish_intent"] = pub_res.artifacts[0].artifact_id
            report.artifacts["publish_record"] = pub_res.artifacts[0].artifact_id
            if pub_res.remote_video_id:
                report.outputs["remote_video_id"] = pub_res.remote_video_id
            if pub_res.remote_short_id:
                report.outputs["remote_short_id"] = pub_res.remote_short_id

        # 11. export outputs next to the store for human review --------------------
        out_dir = self.paths.outputs_dir or (self.paths.work_dir / "outputs")
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in ("proxy", "master", "vertical"):
            if name in report.artifacts:
                aid = report.artifacts[name]
                data = self.store.get_bytes(aid)
                path = out_dir / f"{job.id}_{name}.mp4"
                path.write_bytes(data)
                report.outputs[name] = str(path)
        if "captions" in report.artifacts:
            aid = report.artifacts["captions"]
            data = self.store.get_bytes(aid)
            path = out_dir / f"{job.id}_captions.srt"
            path.write_bytes(data)
            report.outputs["captions_srt"] = str(path)
        font_dir = self.paths.font_dir or (_config_dir() / "fonts")
        tl_obj = Timeline.model_validate(
            json.loads(self.store.get_bytes(report.artifacts["timeline"]).decode("utf-8"))
        )
        if not tl_obj.caption_clips and word_timings:
            from vp.domain.timeline import CaptionClip, CaptionWord, Track, TrackKind
            from vp.media.captions import caption_typeface, group_caption_words

            face, face_px = caption_typeface(
                language, style.captions.font, style.captions.font_size_px
            )
            clips = []
            for i, chunk in enumerate(group_caption_words(word_timings)):
                clips.append(
                    CaptionClip(
                        clip_id=f"cap_{i}",
                        track_id="C1",
                        language=language,
                        direction="rtl" if language == "ur" else "ltr",
                        text=" ".join(w["word"] for w in chunk),
                        words=tuple(
                            CaptionWord(word=w["word"], start_s=w["start_s"], end_s=w["end_s"])
                            for w in chunk
                        ),
                        animation="word_highlight",
                        font_asset_id=face,
                        font_size_px=face_px,
                        timeline_start_s=chunk[0]["start_s"],
                        timeline_end_s=chunk[-1]["end_s"],
                    )
                )
            tl_for_ass = tl_obj.model_copy(
                update={
                    "caption_clips": tuple(clips),
                    "tracks": (*tl_obj.tracks, Track(track_id="C1", kind=TrackKind.CAPTION)),
                }
            )
        else:
            tl_for_ass = tl_obj
        from vp.media.captions import build_ass

        ass_str = build_ass(tl_for_ass, font_dir, style.captions.font, style.captions.font_size_px)
        ass_path = out_dir / f"{job.id}_captions.ass"
        ass_path.write_text(ass_str, encoding="utf-8")
        report.outputs["captions_ass"] = str(ass_path)
        report.timings["total_s"] = round(time.monotonic() - t_all, 2)
        report.cache_hits = self._count_cache_hits(job.id)
        if publishing_blocked:
            job.state = "publishing_blocked"
            report.status = "publishing_blocked"
        else:
            job.state = "delivered_dry_run"
            report.status = "completed"
        self.session.flush()
        if self.resolved_bindings.get("stock_broll", {}).get("adapter") == "pixabay_stock":
            shown.remember(tenant_id, job.id, shown.library_clips(tl_obj.model_dump(mode="json")))
        try:
            from vp.providers.http import finish_run_approval

            finish_run_approval(job.id)
        except Exception:
            pass
        return report

    # -- helpers ----------------------------------------------------------------

    def _ctx(
        self, tenant_id: str, job_id: str, stage: str, profile_hashes: dict[str, str]
    ) -> StageContext:
        return StageContext(
            tenant_id=tenant_id,
            job_id=job_id,
            stage=stage,
            store=self.store,
            profile_hashes=profile_hashes,
            run_id=job_id,
        )

    def _render(
        self,
        stage_ctx: StageContext,
        tenant_id: str,
        job_id: str,
        timeline_ref: ArtifactRef,
        *,
        preset: str,
        fmt: str,
    ) -> Any:
        from vp.media.ffmpeg import ffmpeg_bin

        ffmpeg_bin()  # fail fast with a clear error if ffmpeg is missing
        self._run(
            stage_ctx,
            request=RenderRequest(
                tenant_id=tenant_id,
                job_id=job_id,
                timeline_ref=timeline_ref,
                preset=preset,
                format=fmt,
            ),
            result_type=RenderResult,
        )
        assert self._last_result is not None
        return self._last_result

    _last_result: Any = None

    def _speaking_person(self) -> bool:
        """The presenter step that makes only the seconds on screen, after the edit plan."""
        avatar = getattr(self, "resolved_bindings", {}).get("avatar") or {}
        return avatar.get("adapter") == "presenter_person" and not avatar.get("not_used")

    def _made_with(self, ref: ArtifactRef) -> dict[str, Any]:
        from vp.db.models import ArtifactRow

        row = self.session.get(ArtifactRow, ref.artifact_id)
        return dict(row.params_json) if row else {}

    def _voice_id(self, brief: dict[str, Any]) -> str:
        if brief.get("_supplied_narration"):
            return "supplied"
        return str((self.resolved_bindings.get("voice") or {}).get("voice_id") or "")

    def _person_track(
        self,
        stage: StageContext,
        *,
        brief: dict[str, Any],
        edit_plan_ref: ArtifactRef,
        split_portrait: bool,
        narration_ref: ArtifactRef,
        timings_ref: ArtifactRef,
        words: list[dict[str, Any]],
        voice_s: float,
        total_s: float,
        language: str,
        fmt: str,
    ) -> ArtifactRef:
        from vp.adapters.lipsync_person import appearances_in, whole_talk

        plan = json.loads(self.store.get_bytes(edit_plan_ref.artifact_id).decode("utf-8"))
        result = self._run(
            stage,
            request=AvatarRequest(
                tenant_id=stage.tenant_id,
                job_id=stage.job_id,
                narration_ref=narration_ref,
                timing_map_ref=timings_ref,
                language=Lang(language),
                duration_s=total_s,
                aspect_ratio="16:9" if fmt == "long_form" else "9:16",
                continuity_group="cg_main",
                params={
                    "lipsync": brief["lipsync"],
                    "route": str(brief.get("presenter")),
                    "voice_id": self._voice_id(brief),
                    "voice_s": voice_s,
                    "appearances": whole_talk(words, voice_s)
                    if split_portrait
                    else appearances_in(plan, voice_s),
                },
            ),
            result_type=AvatarResult,
        )
        return _as_ref(self.store.ref_dict(result.artifacts[0].artifact_id))

    def _note_plan_of_the_lips(
        self,
        job: Job,
        *,
        edit_plan_ref: ArtifactRef,
        shots_ref: ArtifactRef,
        narration_ref: ArtifactRef,
        total_duration_s: float,
        recent_changes_s: list[list[float]],
    ) -> None:
        """Before the lips are paid: write down the edit plan they are made for."""
        self.store.objects.put(
            f"checkpoints/{job.id}.lips.json",
            json.dumps(
                {
                    "edit_plan_ref": edit_plan_ref.model_dump(mode="json"),
                    "shots_sha256": shots_ref.sha256,
                    "narration_sha256": narration_ref.sha256,
                    "total_duration_s": total_duration_s,
                    "recent_changes_s": recent_changes_s,
                }
            ).encode("utf-8"),
            "application/json",
        )

    def _plan_of_the_paid_lips(self, job: Job) -> dict[str, Any] | None:
        """What `_note_plan_of_the_lips` wrote, once the lips of this job were sent."""
        from vp.adapters.lipsync_person import lips_sent

        key = f"checkpoints/{job.id}.lips.json"
        if not lips_sent(self.session, job.id) or not self.store.objects.exists(key):
            return None  # without the note the presenter itself refuses to buy other lips
        return dict(json.loads(self.store.objects.get(key).decode("utf-8")))

    def _fault_in_paid_plan(
        self,
        paid: dict[str, Any],
        *,
        shots_ref: ArtifactRef,
        narration_ref: ArtifactRef,
        words: list[dict[str, Any]],
        total_duration_s: float,
    ) -> str:
        """Why the film would be wrong with the plan its lips were made for; "" when it is not.

        Only what is certain. The checks on the finished edit still judge everything else.
        """
        if paid["narration_sha256"] != narration_ref.sha256:
            return "the voice is another one"
        if paid["shots_sha256"] != shots_ref.sha256:
            return "the film shows other scenes"
        if abs(paid["total_duration_s"] - total_duration_s) > 0.001:
            return "the film has another length"
        plan = self.store.get_bytes(paid["edit_plan_ref"]["artifact_id"]).decode("utf-8")
        scenes = json.loads(plan)["scenes"]
        heard = {"word_timings": words, "total_duration_s": total_duration_s}
        if (share := planned_share(scenes, heard)) < OWN_WORDS_LEAST:
            return f"its pictures are with their own words only {share:.0%} of the time"
        return ""

    def _refuse_if_the_person_cannot_appear(
        self, brief: dict[str, Any], style: StyleProfile, fmt: str, render_shorts: bool
    ) -> None:
        """Before the script is paid: refuse only what is certain from the profile and style."""
        if not presenter_asked_for(brief):
            return
        avatar = self.resolved_bindings.get("avatar") or {}
        if not avatar or avatar.get("not_used"):
            raise _presenter_lost("this profile has no presenter")
        if self._speaking_person():
            from vp.adapters.lipsync_person import Person

            Person.of(brief).check(str(brief.get("presenter")), self._voice_id(brief))
        if style.portrait_layout == "presenter_top":
            if not split_screen_shows_the_person(style, fmt, render_shorts):
                raise _presenter_lost("this job does not make the vertical split-screen video")
            return
        if self._speaking_person():
            return  # `show_the_person` marks the scenes, whatever the planner knows
        planning = self.resolved_bindings.get("shot_planning") or {}
        planners = {
            planning.get("adapter"),
            *(fallback["adapter"] for fallback in planning.get("fallbacks", ())),
        }
        if planners <= STOCK_ONLY_PLANNERS:
            raise _presenter_lost("the shot planner of this profile plans only stock footage")

    def _refuse_a_plan_without_the_person(
        self,
        brief: dict[str, Any],
        style: StyleProfile,
        fmt: str,
        render_shorts: bool,
        shots_ref: ArtifactRef,
    ) -> None:
        """Read the saved plan itself, so it holds for every planner and for a resumed job."""
        if not presenter_asked_for(brief):
            return
        if split_screen_shows_the_person(style, fmt, render_shorts):
            return
        plan = json.loads(self.store.get_bytes(shots_ref.artifact_id).decode("utf-8"))
        if not any(scene.get("visual_source") == "avatar" for scene in plan.get("scenes", [])):
            raise _presenter_lost("no scene of the shot plan shows the person")

    def _resolve_adapter_candidates(
        self, request: Any, fallback_adapter_id: str | None = None
    ) -> tuple[list[str], int]:
        capability = getattr(request, "capability", None)
        cap_name = getattr(capability, "value", str(capability)) if capability else None

        binding = getattr(self, "resolved_bindings", {}).get(cap_name) if cap_name else None
        if binding:
            primary = binding["adapter"]
            fallbacks = [fb["adapter"] for fb in binding.get("fallbacks", ())]
            max_repairs = binding.get("max_repairs", 2)
            return [primary, *fallbacks], max_repairs

        if fallback_adapter_id:
            return [fallback_adapter_id], 0
        return [f"fake_{cap_name}"], 0

    def _run(
        self,
        stage_ctx: StageContext,
        *,
        request: Any,
        result_type: Any,
        adapter_id: str | None = None,
    ) -> Any:
        self._current_stage = stage_ctx.stage
        if adapter_id in SCRIPT_STAGE_ADAPTERS or (
            adapter_id in {"supplied_script", "supplied_voice"}
            and request.params.get("supplied_narration")
        ):
            # Explicit supplied inputs must never fall back to paid generation.
            candidates, max_repairs = [adapter_id], 0
        else:
            candidates, max_repairs = self._resolve_adapter_candidates(request, adapter_id)
        last_error = None
        for attempt_idx, chosen_adapter in enumerate(candidates):
            if attempt_idx > max_repairs:
                break
            try:
                _run, result = self.runner.execute(
                    stage_ctx,
                    adapter_id=chosen_adapter,
                    request=request,
                    result_type=result_type,
                    production=True,
                )
                self._last_result = result
                return result
            except Exception as exc:
                last_error = exc
                if (
                    isinstance(exc, PipelineFailure)
                    and exc.failure_type == FailureType.UNKNOWN_OUTCOME
                ):
                    raise  # recover the same paid attempt; a fallback may duplicate spend
                if attempt_idx < len(candidates) - 1 and attempt_idx < max_repairs:
                    continue
                raise
        if last_error:
            raise last_error
        assert self._last_result is not None
        return self._last_result

    def _research_twice(
        self,
        job: Job,
        gaps_ctx: StageContext,
        brief_ref: ArtifactRef,
        research: Callable[..., ArtifactRef],
        searches: tuple[str, ...],
        stage_params: dict[str, Any],
    ) -> ArtifactRef:
        """Search, read, see what is missing, and search for that. Both rounds become one."""
        from vp.providers.ollama import joined_research
        from vp.scripting.research import FIRST_PAGES, MORE_PAGES

        def _load(ref: ArtifactRef) -> dict[str, Any]:
            data: dict[str, Any] = json.loads(self.store.get_bytes(ref.artifact_id).decode("utf-8"))
            return data

        first = research(searches, read_pages=FIRST_PAGES)
        notes_ref = self._run(
            gaps_ctx,
            request=BriefNormalizationRequest(
                tenant_id=job.tenant_id,
                job_id=job.id,
                raw_brief_ref=brief_ref,
                params={**stage_params, "research_artifact_id": first.artifact_id},
            ),
            result_type=BriefNormalizationResult,
            adapter_id=GAPS,
        ).artifacts[0]
        stage_params["notes_artifact_id"] = notes_ref.artifact_id
        more = tuple(_load(notes_ref)["searches"])
        if not more:
            return first
        found = _load(first)
        second = research(
            more, read_pages=MORE_PAGES, known_urls=[s.get("url") for s in found["sources"]]
        )
        row = self.store.put(
            tenant_id=job.tenant_id,
            job_id=job.id,
            data=json.dumps(
                joined_research(found, _load(second)), ensure_ascii=False, indent=2
            ).encode("utf-8"),
            media_type="application/json; charset=utf-8",
            adapter_id="offline_pipeline",
            adapter_version="1.0.0",
            exact_params={"job_id": job.id, "rounds": 2},
        )
        return _as_ref(self.store.ref_dict(row.artifact_id))

    def _promise_length(
        self, job: Job, brief: dict[str, Any], brief_ref: ArtifactRef, script_ref: ArtifactRef
    ) -> tuple[dict[str, Any], ArtifactRef]:
        """Save the length the script really has next to the length that was asked.

        Approval 1 compares the script with what was asked, so a person sees that the video
        gets shorter before the voice is paid. The shot plan and the steps after approval
        use the promised length, which is never longer than the asked one.
        """
        script = json.loads(self.store.get_bytes(script_ref.artifact_id).decode("utf-8"))
        saved = json.loads(self.store.get_bytes(brief_ref.artifact_id).decode("utf-8"))
        asked = float(saved["target_duration_s"])
        promised = min(asked, float(script["spoken_seconds"]))
        row = self.store.put(
            tenant_id=job.tenant_id,
            job_id=job.id,
            data=json.dumps(
                {**saved, "target_duration_s": promised}, ensure_ascii=False, indent=2
            ).encode("utf-8"),
            media_type="application/json",
            adapter_id="script_stage",
            adapter_version="1.0.0",
            exact_params={"asked_s": asked, "promised_s": promised},
        )
        brief = {**brief, "target_duration_s": asked, "promised_duration_s": promised}
        return brief, _as_ref(self.store.ref_dict(row.artifact_id))

    def _with_opening_text(
        self, job: Job, report: PipelineReport, edit_plan_ref: ArtifactRef, text: str
    ) -> ArtifactRef:
        """Ask the editor to show the script's checked opening text over the first picture."""
        try:
            find_browser()
        except GraphicsError as exc:
            report.warnings.append(f"The bold opening text {text!r} is left out: {exc}")
            return edit_plan_ref
        plan = json.loads(self.store.get_bytes(edit_plan_ref.artifact_id).decode("utf-8"))
        # The text itself decides the look: the same script always gives the same video.
        look = _OPENING_LOOKS[int(sha256_hex(text.encode("utf-8")), 16) % len(_OPENING_LOOKS)]
        first = plan["scenes"][0]
        first["graphics"] = [{"template": look, "text": text}, *(first.get("graphics") or [])]
        row = self.store.put(
            tenant_id=job.tenant_id,
            job_id=job.id,
            data=json.dumps(plan, ensure_ascii=False, indent=2).encode("utf-8"),
            media_type="application/json",
            adapter_id="script_stage",
            adapter_version="1.0.0",
            exact_params={"opening_text": text, "template": look},
        )
        return _as_ref(self.store.ref_dict(row.artifact_id))

    def _last_look(
        self,
        stage_ctx: StageContext,
        *,
        report: PipelineReport,
        timeline: dict[str, Any],
        words: list[dict[str, Any]],
        scenes: tuple[dict[str, Any], ...],
        stock_res: Any,
        stock_params: dict[str, Any],
    ) -> dict[str, Any]:
        """Check every picture against the words now spoken over it. Better clips by scene id.

        The voice is paid by now. So a search or a model that does not answer leaves the
        pictures as they are, with a warning; only a limit or a refusal stops the run.
        """
        on_screen = shots_on_screen(timeline, words)
        clips = {str(clip.scene_id): clip for clip in stock_res.candidates}
        looked_at = tuple(s for s in scenes if {str(s["scene_id"])} <= on_screen.keys() & clips)
        if not looked_at:
            return {}
        rules = dict(stock_params["representation_rules"] or {})
        in_use = [str(clip.provider_clip_id) for clip in clips.values() if clip.provider_clip_id]
        rules["excluded_pixabay_ids"] = [*rules.get("excluded_pixabay_ids", []), *in_use]
        directions = [m.detail for m in stock_res.metrics if m.code == "picture_direction"]
        shots = {
            shot: {**on_screen[shot], "clip": clips[shot].model_dump(mode="json")}
            for shot in (str(scene["scene_id"]) for scene in looked_at)
        }
        try:
            result = self._run(
                stage_ctx,
                request=StockSearchRequest(
                    **{
                        **stock_params,
                        "scenes": looked_at,
                        "representation_rules": rules,
                        "params": {
                            **stock_params["params"],
                            "last_look": {
                                "direction": directions[0] if directions else {},
                                "shots": shots,
                            },
                        },
                    }
                ),
                result_type=StockSearchResult,
            )
        except PipelineFailure as exc:
            if exc.failure_type in (FailureType.POLICY_BLOCKED, FailureType.BUDGET_BLOCKED):
                raise
            report.warnings.append(f"The last look at the pictures was not finished: {exc.message}")
            return {}
        report.metrics["last_look"] = [m.detail for m in result.metrics]
        return {str(clip.scene_id): clip for clip in result.candidates}

    def _with_library_credit(
        self, job: Job, metadata_ref: ArtifactRef, timeline_ref: ArtifactRef
    ) -> ArtifactRef:
        """The post text with the credit that a library in the video asks for."""
        timeline = json.loads(self.store.get_bytes(timeline_ref.artifact_id).decode("utf-8"))
        providers = {
            str((clip.get("visual_intent") or {}).get("provider") or "")
            for clip in timeline.get("video_clips") or ()
        }
        metadata = json.loads(self.store.get_bytes(metadata_ref.artifact_id).decode("utf-8"))
        text = str(metadata.get("description") or "")
        credited = coverr.with_post_credit(text, providers)
        if credited == text:
            return metadata_ref
        row = self.store.put(
            tenant_id=job.tenant_id,
            job_id=job.id,
            data=json.dumps({**metadata, "description": credited}, ensure_ascii=False).encode(),
            media_type="application/json",
            adapter_id="library_credit",
            adapter_version="1",
            exact_params={"credit": coverr.POST_CREDIT, "of": metadata_ref.artifact_id},
        )
        return _as_ref(self.store.ref_dict(row.artifact_id))

    def _recent_changes(self, job: Job, *, planned: bool = False) -> list[list[float]]:
        """When the picture changes in the client's last approved videos.

        The planner and the check on the finished file must see the same videos, so
        `planned` leaves out what was approved after this job's timeline was built. A film whose
        lips are paid keeps its edit plan, so it is only compared with the videos of that time.
        """
        if paid := self._plan_of_the_paid_lips(job):
            return [list(changes) for changes in paid["recent_changes_s"]]
        approved = (
            select(Approval.job_id)
            .where(
                Approval.tenant_id == job.tenant_id,
                Approval.job_id != job.id,
                Approval.kind == "approval2",
                Approval.decision == "approved",
            )
            .group_by(Approval.job_id)
            .order_by(func.max(Approval.decided_at).desc())
            .limit(RECENT_VIDEOS)
        )
        versions = select(TimelineVersionRow).order_by(TimelineVersionRow.version.desc()).limit(1)
        if planned:
            own = self.session.scalars(versions.where(TimelineVersionRow.job_id == job.id)).first()
            if own is not None:
                approved = approved.where(Approval.decided_at <= own.created_at)
        rows = [
            self.session.scalars(versions.where(TimelineVersionRow.job_id == other)).first()
            for other in self.session.scalars(approved).all()
        ]
        return [list(timeline_rhythm(row.content_json).changes_s) for row in rows if row]

    def _direction(self, report: PipelineReport) -> dict[str, Any] | None:
        """What the AI director chose, or why the automatic edit was used; None without it."""
        plan_id = report.artifacts.get("edit_plan")
        if not plan_id:
            return None
        found = json.loads(self.store.get_bytes(plan_id).decode("utf-8")).get("direction")
        return dict(found) if found else None

    def _tell_what_is_missing(self, report: PipelineReport, timeline_ref: ArtifactRef) -> None:
        """Ideas of the AI editor and texts that this film does not show, as warnings, once."""
        cut = json.loads(self.store.get_bytes(timeline_ref.artifact_id).decode("utf-8"))
        lines = texts_left_out(cut)
        if plan_id := report.artifacts.get("edit_plan"):
            plan = json.loads(self.store.get_bytes(plan_id).decode("utf-8"))
            lines = unused_ideas(plan) + lines
        report.warnings += [line for line in lines if line not in report.warnings]

    def _insert_media_meta(self, insert: dict[str, Any]) -> dict[str, Any]:
        """Real length and sound of a client's clip; a photo has neither."""
        media = insert["media"]
        kind = insert.get("media_kind", "video")
        if kind == "photo" or str(media.get("media_type", "")).startswith("image/"):
            return {"kind": "photo"}
        with tempfile.TemporaryDirectory(prefix="vp_insert_") as folder:
            path = Path(folder) / "clip"
            path.write_bytes(self.store.get_bytes(media["artifact_id"]))
            try:
                probe = ffprobe(path)
            except FFmpegError as exc:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    f"The client clip of insert {insert.get('insert_id')} cannot be read",
                ) from exc
        return {"duration_s": probe.duration_s, "has_audio": probe.has_audio, "kind": kind}

    def _collect_job_components(
        self,
        tenant_id: str,
        assets: dict[str, Any],
        owner_inserts: list[dict[str, Any]],
        stock_res: Any,
    ) -> list[dict[str, Any]]:
        from sqlalchemy import select

        from vp.db.models import RightsRecordRow
        from vp.fixtures import ensure_fixture_rights

        # Ensure standard fixture rights records exist with CC0-1.0 clearance for offline testing
        ensure_fixture_rights(self.session, tenant_id)

        rows = (
            self.session.execute(
                select(RightsRecordRow).where(RightsRecordRow.tenant_id == tenant_id)
            )
            .scalars()
            .all()
        )
        rights_by_kind_subj = {f"{r.kind}:{r.subject}": r for r in rows}
        rights_by_id = {r.rights_id: r for r in rows}

        components: list[dict[str, Any]] = []

        # 1. Stock footage
        if "stock" in assets:
            candidates = (
                list(stock_res.candidates)
                if (hasattr(stock_res, "candidates") and stock_res.candidates)
                else []
            )
            providers: dict[str, Any] = {}
            if candidates:
                for cand in candidates:
                    prov = getattr(cand, "provider", "") or "stock"
                    providers.setdefault(prov, cand)
            else:
                providers["stock"] = None
            for prov, cand in providers.items():
                cand_lic = (
                    getattr(cand, "licence_type", "CC0-1.0") if cand else "CC0-1.0"
                ) or "CC0-1.0"
                rr = rights_by_kind_subj.get(f"stock_footage:{prov}") or rights_by_kind_subj.get(
                    "stock_footage:stock"
                )
                cleared = (
                    (rr.commercial_use_cleared and rr.consent in ("granted", "not_applicable"))
                    if rr
                    else (
                        cand_lic.lower()
                        in ("commercial", "commercial_royalty_free", "cc0", "cc0-1.0")
                        and "fixture" not in cand_lic.lower()
                    )
                )
                if prov == "pixabay":
                    lic = (
                        rr.meta_json.get("licence_type") if (rr and rr.meta_json) else cand_lic
                    ) or "CC0-1.0"
                else:
                    lic = cand_lic
                components.append(
                    {
                        "kind": "stock_footage",
                        "subject": prov,
                        "licence_type": lic,
                        "commercial_use_cleared": cleared,
                        "consent": rr.consent if rr else ("granted" if cleared else "pending"),
                    }
                )

        # 2. Music
        if "music" in assets:
            rr = rights_by_kind_subj.get("music:background_music") or rights_by_kind_subj.get(
                "music:music"
            )
            cleared = (
                (rr.commercial_use_cleared and rr.consent in ("granted", "not_applicable"))
                if rr
                else False
            )
            lic = (
                rr.meta_json.get("licence_type")
                if (rr and rr.meta_json)
                else ("commercial" if cleared else "fixture (unlicensed)")
            )
            components.append(
                {
                    "kind": "music",
                    "subject": "background_music",
                    "licence_type": lic,
                    "commercial_use_cleared": cleared,
                    "consent": rr.consent if rr else ("granted" if cleared else "pending"),
                }
            )

        # 3. AI / Video gen
        if "generated_video" in assets:
            rr = rights_by_kind_subj.get("ai_output:generated_video") or rights_by_kind_subj.get(
                "ai_output:video"
            )
            cleared = (
                (rr.commercial_use_cleared and rr.consent in ("granted", "not_applicable"))
                if rr
                else False
            )
            lic = (
                rr.meta_json.get("licence_type")
                if (rr and rr.meta_json)
                else ("commercial" if cleared else "fixture (unlicensed)")
            )
            components.append(
                {
                    "kind": "ai_output",
                    "subject": "generated_video",
                    "licence_type": lic,
                    "commercial_use_cleared": cleared,
                    "consent": rr.consent if rr else ("granted" if cleared else "pending"),
                }
            )

        # 4. AI / Image gen
        if "generated_image" in assets:
            rr = rights_by_kind_subj.get("ai_output:generated_image") or rights_by_kind_subj.get(
                "ai_output:image"
            )
            cleared = (
                (rr.commercial_use_cleared and rr.consent in ("granted", "not_applicable"))
                if rr
                else False
            )
            lic = (
                rr.meta_json.get("licence_type")
                if (rr and rr.meta_json)
                else ("commercial" if cleared else "fixture (unlicensed)")
            )
            components.append(
                {
                    "kind": "ai_output",
                    "subject": "generated_image",
                    "licence_type": lic,
                    "commercial_use_cleared": cleared,
                    "consent": rr.consent if rr else ("granted" if cleared else "pending"),
                }
            )

        # 5. Avatar
        if "avatar" in assets:
            from vp.db.models import ArtifactRow
            from vp.domain.lipsync_rights import real_lipsync_components

            avatar_row = self.session.get(ArtifactRow, assets["avatar"]["artifact_id"])
            if (
                avatar_row
                and avatar_row.adapter_id in ("lipsync_avatar", "presenter_person")
                and (avatar_row.params_json.get("simulated_backend") is not True)
            ):
                components.extend(
                    real_lipsync_components(
                        tenant_id,
                        avatar_row.params_json.get("source_sha256", ""),
                        rows,
                        avatar_row.params_json.get("model", "ByteDance/LatentSync-1.6"),
                    )
                )
            else:
                rr = rights_by_kind_subj.get("face:avatar") or rights_by_kind_subj.get(
                    "face:avatar_identity"
                )
                cleared = (
                    (rr.commercial_use_cleared and rr.consent in ("granted", "not_applicable"))
                    if rr
                    else False
                )
                lic = (
                    rr.meta_json.get("licence_type")
                    if (rr and rr.meta_json)
                    else ("commercial" if cleared else "fixture (unlicensed)")
                )
                components.append(
                    {
                        "kind": "face",
                        "subject": "avatar_identity",
                        "licence_type": lic,
                        "commercial_use_cleared": cleared,
                        "consent": rr.consent if rr else ("granted" if cleared else "pending"),
                    }
                )

        # 6. Owner inserts
        for ins in owner_inserts:
            ins_id = ins.get("insert_id", "owner_insert")
            rid = ins.get("rights_record_id")
            rr = (
                rights_by_id.get(rid)
                if rid
                else (
                    rights_by_kind_subj.get(f"owner_media:{ins_id}")
                    or rights_by_kind_subj.get(
                        f"owner_media:{ins.get('media', {}).get('artifact_id')}"
                    )
                )
            )
            if not rr:
                for r in rows:
                    if r.kind == "owner_media":
                        rr = r
                        break
            cleared = (
                (rr.commercial_use_cleared and rr.consent in ("granted", "not_applicable"))
                if rr
                else False
            )
            lic = (
                rr.meta_json.get("licence_type")
                if (rr and rr.meta_json)
                else ("owner_authorized" if cleared else "unauthorized_or_fixture")
            )
            components.append(
                {
                    "kind": "owner_media",
                    "subject": ins_id,
                    "licence_type": lic,
                    "commercial_use_cleared": cleared,
                    "consent": rr.consent if rr else "pending",
                }
            )

        return components

    def _rights_snapshot(self, tenant_id: str) -> list[dict[str, Any]]:
        from sqlalchemy import select

        from vp.db.models import RightsRecordRow

        rows = (
            self.session.execute(
                select(RightsRecordRow).where(RightsRecordRow.tenant_id == tenant_id)
            )
            .scalars()
            .all()
        )
        return [
            {
                "kind": r.kind,
                "subject": r.subject,
                "commercial_use_cleared": r.commercial_use_cleared,
            }
            for r in rows
        ]

    def _steps_so_far(self, job_id: str) -> set[str]:
        from sqlalchemy import select

        from vp.db.models import StageRun

        return set(
            self.session.execute(select(StageRun.stage).where(StageRun.job_id == job_id)).scalars()
        )

    def _count_cache_hits(self, job_id: str) -> int:
        from sqlalchemy import select

        from vp.db.models import StageRun

        rows = (
            self.session.execute(
                select(StageRun).where(StageRun.job_id == job_id, StageRun.status == "cached")
            )
            .scalars()
            .all()
        )
        return len(rows)


# Stack profiles that make provider calls. A job on one of them is real.
_REAL_STACK_PREFIXES = ("ollama_cloud", "openai", "self_hosted", "baseline_external")


def _automatic_note(session: Session, job: Job) -> str:
    """What to write in the approval record instead of a person's name."""
    from vp.ledger import shared as shared_spend

    del session
    if shared_spend.is_test_run(job.id):
        return "test video, never publishable"
    return "offline test"


def _refuse_auto_approve_on_real_job(session: Session, job: Job) -> None:
    """Automatic approval exists for offline tests and marked test videos (A3).

    A test video is the owner's decision of 28 Dec: it runs through without
    waiting at approval 1 and 2, it is marked as a test, it can never be
    published -- `require_owner_approvals_for_publish` sees only an automatic
    approval -- and it spends only from the one total amount the owner approved
    beforehand. The mark is the entry in the shared spend record, which the
    record itself refuses to make without that amount, so this cannot be turned
    on by a brief, a prompt or a profile. Everything else is refused as before,
    and a real video still waits for a named person at both approvals.
    """
    from vp.db.models import LedgerEntry
    from vp.ledger import shared as shared_spend
    from vp.providers.http import network_policy

    if shared_spend.is_test_run(job.id):
        return

    reasons = []
    if network_policy() != "deny":
        reasons.append(f"network policy is {network_policy()!r}")
    profile = job.stack_profile or ""
    if profile.startswith(_REAL_STACK_PREFIXES):
        reasons.append(f"stack profile {profile!r} calls real providers")
    paid = session.execute(
        select(LedgerEntry.id).where(
            LedgerEntry.job_id == job.id,
            (LedgerEntry.estimated_minor > 0) | (LedgerEntry.settled_minor > 0),
        )
    ).first()
    if paid is not None:
        reasons.append("the job has paid provider calls")
    if reasons:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "automatic approval is not allowed on a real or paid job ("
            + "; ".join(reasons)
            + "). A named person approves with `vp approve`.",
            {"job_id": job.id},
        )


def _config_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "config"


def _targets_document() -> TargetsDocument:

    return load_targets_document(_config_dir() / "targets.yaml")


def _qc_summary(qc_res: QCResult) -> dict[str, Any]:
    return {
        "overall": qc_res.overall,
        "checks": [
            {"check": c.check, "passed": c.passed, "message": c.message}
            | ({"warning": True} if c.warning else {})
            for c in qc_res.checks
        ],
    }


def effective_timeline_duration(
    target_s: float,
    narration_s: float,
    last_caption_end_s: float,
    spoken_tolerance_pct: float = 0.0,
    calm_end_s: float = 0.0,
    limits_s: tuple[float, ...] = (),
) -> float:
    """Keep every spoken caption inside the video without relaxing duration QC.

    A voice that reads faster than the target, but within the spoken-duration
    tolerance the script already met, sets the video length: a fixed target
    would leave a silent tail that fails the audio/video length check.

    The film may stay until `calm_end_s`, a moment after the last sound; the renderer
    fills the sound for that moment. A film within one of `limits_s` stays within it.
    The length is in whole thousandths of a second and never shorter than the last word.
    """
    speech_s = max(narration_s, last_caption_end_s)
    if 0 < speech_s < target_s and speech_s >= target_s * (1 - spoken_tolerance_pct):
        length_s = speech_s
    else:
        length_s = max(target_s, speech_s)
    limit_s = min((limit for limit in limits_s if limit >= length_s), default=calm_end_s)
    # The timeline keeps thousandths, word times are finer: round up, or the last word
    # (60.600333 s) would end after the film (60.600 s).
    return math.ceil(max(length_s, min(calm_end_s, limit_s)) * 1000 - 1e-5) / 1000
