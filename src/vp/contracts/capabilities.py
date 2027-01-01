"""Typed request/result contracts per capability (brief §5.4).

Major capabilities get explicit typed fields; simpler ones extend the shared
envelopes with focused fields. All are frozen pydantic models so requests and
results hash deterministically for cache keys and benchmarks.
"""

from __future__ import annotations

from enum import StrEnum as _StrEnum
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vp.contracts.base import (
    ArtifactRef,
    BaseRequest,
    BaseResult,
    Capability,
    MetricValue,
)


class Lang(_StrEnum):
    URDU = "ur"
    ENGLISH = "en"


class AnchorKind(_StrEnum):
    SCRIPT_SEGMENT = "script_segment"
    SCENE = "scene"
    SEMANTIC = "semantic"
    TIMECODE = "timecode"


# --- research & evidence -----------------------------------------------------


class ResearchRequest(BaseRequest):
    capability: Capability = Capability.RESEARCH
    topic: str
    format_policy: dict[str, Any] = Field(default_factory=dict)  # claim-bearing or not
    queries: tuple[str, ...] = ()
    is_supplemental: bool = False


class SourceRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str | None = None
    identifier: str | None = None
    retrieved_at: str  # ISO-8601
    title: str
    publisher: str
    content_sha256: str
    publication_date: str | None = None
    inferred_publication_date: str | None = None  # URL path only; never a confirmed date
    excerpt_ref: ArtifactRef | None = None  # permitted snapshot/excerpt
    status: str = "verified"  # "verified" | "unverified" (§A4)
    unresolved_risks: tuple[str, ...] = ()


class ClaimStatus(_StrEnum):
    SUPPORTED = "supported"
    CONFLICTING = "conflicting"
    UNSUPPORTED = "unsupported"
    OPINION = "opinion"
    NOT_APPLICABLE = "not_applicable"


class ClaimMapEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    claim_id: str
    status: ClaimStatus
    source_ids: tuple[str, ...] = ()
    statement: str = ""
    source: str | None = None
    source_url: str | None = None
    publication_date: str | None = None
    retrieval_date: str | None = None
    note: str = ""
    quote: str | None = None
    segment_id: str | None = None
    sentence: str | None = None

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)


class ResearchResult(BaseResult):
    sources: tuple[SourceRecord, ...] = ()
    claim_map: tuple[ClaimMapEntry, ...] = ()
    unresolved_risks: tuple[str, ...] = ()


class EvidenceReviewRequest(BaseRequest):
    capability: Capability = Capability.EVIDENCE_REVIEW
    claims_ref: ArtifactRef
    sources_ref: ArtifactRef
    repair_attempt: int = 0
    allow_repair: bool = False
    allow_search: bool = True


class EvidenceReviewResult(BaseResult):
    claim_map: tuple[ClaimMapEntry, ...] = ()
    unresolved_risks: tuple[str, ...] = ()
    evidence_key: str = ""
    idempotency_key: str = ""
    repair_attempt: int = 0
    schema_version: str = "1.0"
    extra: dict[str, Any] = Field(default_factory=dict)


# --- brief & script ----------------------------------------------------------


class BriefNormalizationRequest(BaseRequest):
    capability: Capability = Capability.BRIEF_NORMALIZATION
    raw_brief_ref: ArtifactRef


class NormalizedBrief(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    language: Lang
    format: str  # long_form | shorts
    target_duration_s: int
    style_profile: str
    owner_inserts: tuple[dict[str, Any], ...] = ()  # InsertRequest dicts, §5.8
    topic_category: str | None = None
    representation_rules: Any = None
    synthetic_disclosure: bool | None = None
    strict_checks: bool = True
    audience_region: str | None = None


class BriefNormalizationResult(BaseResult):
    brief: NormalizedBrief | None = None
    brief_ref: ArtifactRef | None = None


class ScriptWritingRequest(BaseRequest):
    capability: Capability = Capability.SCRIPT_WRITING
    brief_ref: ArtifactRef
    research_ref: ArtifactRef | None = None  # per format policy
    strict_checks: bool = True


People = Literal["man", "woman", "both", "child", ""]
WayOfLife = Literal["poor", "ordinary", "well-off", ""]


class PictureNumber(BaseModel):
    """An amount from a fact card that can be drawn, such as 68 of 100 women."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str = Field(min_length=1)
    value: float
    of: float | None = None


class PictureNote(BaseModel):
    """What a picture must show, or not contradict, at one sentence. In English.

    Empty is the normal case and means that nobody says it. ``people``, ``country`` and ``life``
    stand in the sentence or its fact card; the other fields help the search.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    who: str = ""  # with job and age when they are said: "elderly farmer"
    people: People = ""
    country: str = ""
    place: str = ""  # "village field"
    life: WayOfLife = ""
    does: str = ""  # "sends a photo of a sick plant"
    topic_here: str = ""  # the topic as a camera sees it here: "an answer on a phone screen"
    things: tuple[str, ...] = ()  # can be shown without any person
    numbers: tuple[PictureNumber, ...] = ()


class ThoughtPicture(PictureNote):
    """The note of one thought inside a line that holds several. ``text`` is what is said there."""

    text: str = Field(min_length=1)


class ScriptSentence(BaseModel):
    """One spoken sentence, saved in ``ScriptSegment.sentences``.

    The id does not change after approval 1, so voice, presenter and edit can point at the
    same line. Every field after ``text`` is a wish; a stage may ignore what it cannot do.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    sentence_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    source_ids: tuple[str, ...] = ()
    tone: str = ""  # a word or two for the voice, such as "calm" or "surprised"
    stress: tuple[str, ...] = ()  # words of this sentence that the voice should stress
    on_camera: bool = False  # the presenter is on screen while this is spoken
    picture: PictureNote | None = None  # only from the new script stage
    # One note for each thought of a line with several. The texts, joined by single spaces, are
    # ``text``. Empty when the line is one thought, and for a script from before 2 January 2027.
    pictures: tuple[ThoughtPicture, ...] = ()

    @model_validator(mode="after")
    def _stress_is_spoken(self) -> Self:
        unspoken = [word for word in self.stress if word not in self.text]
        if unspoken:
            raise ValueError(f"words to stress are not in the sentence: {unspoken}")
        return self


class ScriptSegment(BaseModel):
    """Durable-ID script segment; IDs survive edits and re-timing (§5.8)."""

    model_config = ConfigDict(frozen=True)

    segment_id: str
    text: str
    kind: str = "narration"  # narration|hook|cta|chapter
    target_duration_s: float | None = None
    source_ids: tuple[str, ...] = ()
    is_opinion: bool = False
    claim_id: str = ""
    # Older scripts hold loose entries here. The new script stage saves ``ScriptSentence``.
    sentences: tuple[dict[str, Any], ...] = ()
    # What the viewer could see during this line: 4-6 short stock-searchable
    # descriptions (1-3 plain nouns each), best first. Later entries are
    # substitutes when the first ones have no usable footage.
    visuals: tuple[str, ...] = ()

    def spoken_sentences(self) -> tuple[ScriptSentence, ...]:
        """The sentences with a fixed id. Empty for a script saved before they existed."""
        fields = ScriptSentence.model_fields
        return tuple(
            ScriptSentence.model_validate({k: v for k, v in entry.items() if k in fields})
            for entry in self.sentences
            if entry.get("sentence_id")
        )


class ScriptWritingResult(BaseResult):
    segments: tuple[ScriptSegment, ...] = ()
    script_ref: ArtifactRef | None = None
    flagged_latin_words: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class ScriptReviewRequest(BaseRequest):
    capability: Capability = Capability.SCRIPT_REVIEW
    script_ref: ArtifactRef
    evidence_ref: ArtifactRef | None = None
    strict_checks: bool = True
    topic: str = ""  # what the client asked for; the script must answer it


class ScriptReviewResult(BaseResult):
    approved: bool
    issues: tuple[str, ...] = ()
    claim_map_ref: ArtifactRef | None = None
    verdict: str = "approve"
    reasons: tuple[str, ...] = ()
    script_sha256: str = ""
    rubric_scores: dict[str, float] = Field(default_factory=dict)


# --- planning ----------------------------------------------------------------


class ShotPlanningRequest(BaseRequest):
    capability: Capability = Capability.SHOT_PLANNING
    script_ref: ArtifactRef
    brief_ref: ArtifactRef


class SceneShot(BaseModel):
    model_config = ConfigDict(frozen=True)

    scene_id: str
    script_segment_ids: tuple[str, ...] = ()
    visual_source: str  # avatar|stock|generated_video|generated_image|owner_media|graphics
    visual_query: str = ""  # short English visual query for stock search
    main_subject: str = ""
    sentence: str = ""
    context: str = ""
    shot_size: str = ""
    exclude_terms: tuple[str, ...] = ()
    beat_id: str = ""
    section_id: str = ""
    card_kind: str = ""
    card_text: str = ""
    visual_queries: tuple[str, ...] = ()
    reason: str = ""  # why this source was chosen (§5.7)
    continuity_group: str = ""
    # Substitute subjects for this shot, best first, tried when main_subject has
    # too little matching stock (from the line's visuals and the planner).
    alternates: tuple[str, ...] = ()
    # What the script says about the pictures of its sentences, in their order. Empty when the
    # script has no notes or its saved sentences are not the spoken text.
    picture_notes: tuple[dict[str, Any], ...] = ()
    # The subject this shot had before plan grounding replaced it; empty if kept.
    grounded_from: str = ""


class ShotPlanningResult(BaseResult):
    scenes: tuple[SceneShot, ...] = ()


class EditPlanningRequest(BaseRequest):
    capability: Capability = Capability.EDIT_PLANNING
    script_ref: ArtifactRef
    shots_ref: ArtifactRef
    style_profile_hash: str


class EditPlanningResult(BaseResult):
    edit_plan_ref: ArtifactRef | None = None


class PlanningPreviewRequest(BaseRequest):
    capability: Capability = Capability.PLANNING_PREVIEW
    edit_plan_ref: ArtifactRef
    max_seconds: int = 30  # cheap animatic


class PlanningPreviewResult(BaseResult):
    animatic_ref: ArtifactRef | None = None


# --- voice & avatar ----------------------------------------------------------


class VoiceRequest(BaseRequest):
    capability: Capability = Capability.VOICE
    text_ref: ArtifactRef
    language: Lang
    voice_profile: str = "default"
    # The voice and model bound in the stack profile; None leaves the choice to the adapter.
    voice_id: str | None = None
    model_id: str | None = None
    speaking_rate: float = Field(default=1.0, ge=0.5, le=2.0)


class WordTiming(BaseModel):
    model_config = ConfigDict(frozen=True)

    word: str
    start_s: float = Field(ge=0)
    end_s: float = Field(ge=0)


class VoiceResult(BaseResult):
    audio: ArtifactRef | None = None
    word_timings: tuple[WordTiming, ...] = ()
    measured_duration_s: float | None = None


class AvatarRequest(BaseRequest):
    """Contract per brief §5.6 — vendor-specific logic stays out of the timeline."""

    capability: Capability = Capability.AVATAR
    identity_refs: tuple[ArtifactRef, ...] = ()  # character reference artifacts
    narration_ref: ArtifactRef  # final narration = audio authority
    timing_map_ref: ArtifactRef  # word-level timings artifact
    language: Lang
    duration_s: float = Field(gt=0)
    aspect_ratio: str  # "16:9" | "9:16"
    framing: str = "medium"
    safe_area: dict[str, float] = Field(default_factory=dict)
    continuity_group: str


class AvatarResult(BaseResult):
    video: ArtifactRef | None = None
    returned_audio: ArtifactRef | None = None  # preserved, never silently substituted (§5.6)
    native_width: int | None = None
    native_height: int | None = None
    native_fps: float | None = None
    codec: str | None = None
    audio_alignment_offset_s: float | None = (
        None  # None means mouth-to-speech alignment not measured
    )
    watermark: str = "unknown"  # present|absent|unknown
    licence_status: str = "unknown"


# --- footage & images --------------------------------------------------------


class StockSearchRequest(BaseRequest):
    capability: Capability = Capability.STOCK_BROLL
    queries: tuple[str, ...]
    aspect_ratio: str
    max_candidates: int = Field(default=10, ge=1, le=100)
    representation_rules: Any = None
    scenes: tuple[dict[str, Any], ...] = ()
    language: str = ""
    owner_media_dir: str = ""


class StockCandidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    clip_ref: ArtifactRef | None = None  # set once downloaded
    preview_ref: ArtifactRef | None = None
    clip: ArtifactRef | None = None
    provider: str
    licence_type: str
    attribution_required: bool
    retrieval_date: str
    duration_s: float | None = None
    source_page_url: str | None = None
    query: str | None = None
    provider_clip_id: str | None = None
    scene_id: str | None = None
    relevance_score: float | None = None
    visual_score: float | None = None
    tags: str | None = None
    uploader: str | None = None
    media_kind: str = "video"
    actual_shot_size: str | None = None
    subject: str = ""
    context: str = ""
    sentence: str = ""
    requested_shot_size: str = ""
    grade: str | None = None
    grounded_from: str = ""
    # The shares of the width between which an upright cut must keep everything.
    keep: tuple[float, float] | None = None

    def __getitem__(self, item: str) -> Any:
        val = getattr(self, item)
        if isinstance(val, ArtifactRef):
            return val.model_dump(mode="json")
        return val


class StockSearchResult(BaseResult):
    candidates: tuple[StockCandidate, ...] = ()


class VideoGenerationRequest(BaseRequest):
    capability: Capability = Capability.VIDEO_GENERATION
    prompt_ref: ArtifactRef
    mode: str = "text_to_video"  # text_to_video | image_to_video
    image_ref: ArtifactRef | None = None  # required for image_to_video
    duration_s: float = Field(gt=0, le=60)
    aspect_ratio: str
    synthetic_output: bool = True  # realistic AI footage → disclosure (§5.7/§5.15)


class VideoGenerationResult(BaseResult):
    video: ArtifactRef | None = None
    provider_job_id: str | None = None


class ImageGenerationRequest(BaseRequest):
    capability: Capability = Capability.IMAGE_GENERATION
    prompt_ref: ArtifactRef
    aspect_ratio: str
    synthetic_output: bool = True


class ImageGenerationResult(BaseResult):
    image: ArtifactRef | None = None


# --- owner media & matching --------------------------------------------------


class OwnerMediaAnalysisRequest(BaseRequest):
    capability: Capability = Capability.OWNER_MEDIA_ANALYSIS
    media_ref: ArtifactRef
    want_transcript: bool = True
    want_faces: bool = True


class OwnerMediaAnalysisResult(BaseResult):
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    orientation: str | None = None  # landscape|portrait|square
    face_count: int | None = None
    transcript_ref: ArtifactRef | None = None


class AssetMatchingRequest(BaseRequest):
    capability: Capability = Capability.ASSET_MATCHING
    script_ref: ArtifactRef
    candidates_ref: ArtifactRef
    ranking_method: str = "keyword_overlap_v1"  # recorded with licence (§5.7)


class AssetMatch(BaseModel):
    model_config = ConfigDict(frozen=True)

    scene_id: str
    candidate_index: int
    score: float
    rationale: str = ""


class AssetMatchingResult(BaseResult):
    matches: tuple[AssetMatch, ...] = ()


# --- graphics, captions, music, sfx -----------------------------------------


class GraphicsRequest(BaseRequest):
    capability: Capability = Capability.GRAPHICS
    kind: str  # title|lower_third|callout|chapter_card|end_screen
    text_ref: ArtifactRef
    language: Lang
    aspect_ratio: str


class GraphicsResult(BaseResult):
    graphic_ref: ArtifactRef | None = None


class CaptionsRequest(BaseRequest):
    capability: Capability = Capability.CAPTIONS
    narration_ref: ArtifactRef
    word_timings_ref: ArtifactRef
    language: Lang
    mode: str = "sidecar"  # sidecar (long-form) | burned (Shorts, animated) (§2.4)
    aspect_ratio: str


class CaptionsResult(BaseResult):
    caption_ref: ArtifactRef | None = None  # .srt/.vtt sidecar or burned overlay spec


class MusicRequest(BaseRequest):
    capability: Capability = Capability.MUSIC
    style: str = "neutral"
    duration_s: float = Field(gt=0)
    ducking: bool = True


class MusicResult(BaseResult):
    audio: ArtifactRef | None = None


class SfxRequest(BaseRequest):
    capability: Capability = Capability.SFX
    kind: str  # whoosh|pop|transition
    placement_s: float = Field(ge=0)


class SfxResult(BaseResult):
    audio: ArtifactRef | None = None


# --- edit, render, interchange ----------------------------------------------


class TimelineBuildingRequest(BaseRequest):
    capability: Capability = Capability.TIMELINE_BUILDING
    edit_plan_ref: ArtifactRef
    style_profile_hash: str
    format: str = "long_form"


class TimelineBuildingResult(BaseResult):
    timeline_ref: ArtifactRef | None = None
    timeline_hash: str | None = None
    scenes_matching_own_query_count: int | None = None
    total_stock_scenes_count: int | None = None


class RenderRequest(BaseRequest):
    capability: Capability = Capability.RENDERING
    timeline_ref: ArtifactRef
    preset: str  # proxy | master
    format: str = "long_form"  # long_form | shorts


class RenderResult(BaseResult):
    video: ArtifactRef | None = None
    render_seconds: float | None = None
    encoder: str | None = None
    width: int | None = None
    height: int | None = None
    duration_s: float | None = None


class ReframingRequest(BaseRequest):
    capability: Capability = Capability.REFRAMING
    timeline_ref: ArtifactRef
    source_aspect: str = "16:9"
    target_aspect: str = "9:16"
    face_aware: bool = True  # propose vertical framing; flag scenes when it fails (§5.13)
    style_profile: dict[str, Any] | None = None


class ReframingResult(BaseResult):
    timeline_ref: ArtifactRef | None = None
    flagged_scene_ids: tuple[str, ...] = ()


class InterchangeRequest(BaseRequest):
    capability: Capability = Capability.TIMELINE_INTERCHANGE
    timeline_ref: ArtifactRef
    direction: str  # export | import
    target: str = "davinci_resolve"
    bundle_media: bool = True


class UnsupportedFeature(BaseModel):
    model_config = ConfigDict(frozen=True)

    feature: str
    detail: str = ""


class InterchangeResult(BaseResult):
    bundle_ref: ArtifactRef | None = None
    unsupported_features: tuple[UnsupportedFeature, ...] = ()


# --- QC ----------------------------------------------------------------------


class QCRequest(BaseRequest):
    """Shared envelope for technical/visual/edit/policy QC checks."""

    capability: Capability
    subject_ref: ArtifactRef
    timeline_ref: ArtifactRef | None = None
    checks: tuple[str, ...] = ()


class QCCheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    check: str
    passed: bool
    metric: MetricValue | None = None
    message: str = ""
    warning: bool = False  # passed, but the owner should see it at Approval 2


class QCResult(BaseResult):
    checks: tuple[QCCheckResult, ...] = ()
    overall: str = "unknown"  # pass|fail|needs_review
    contains_synthetic_media: bool | None = None  # compliance decision (policy QC)


# --- metadata, publishing, verification, retention ---------------------------


class MetadataRequest(BaseRequest):
    capability: Capability = Capability.METADATA_THUMBNAIL
    script_ref: ArtifactRef
    timeline_ref: ArtifactRef
    language: Lang
    topic: str = ""
    brief_ref: ArtifactRef | None = None


class MetadataResult(BaseResult):
    title: str = ""
    description: str = ""
    tags: tuple[str, ...] = ()
    chapters: tuple[dict[str, Any], ...] = ()
    thumbnail_ref: ArtifactRef | None = None


class PublishRequest(BaseRequest):
    capability: Capability = Capability.PUBLISHING
    video_ref: ArtifactRef
    metadata_ref: ArtifactRef
    captions_ref: ArtifactRef | None = None
    vertical_video_ref: ArtifactRef | None = None
    publish_record_ref: ArtifactRef | None = None
    visibility: str = "private"  # dry-run default; private-first (§5.15)
    dry_run: bool = True  # CI can never perform a real upload
    contains_synthetic_media: bool = False
    strict_checks: bool = True


class PublishResult(BaseResult):
    remote_video_id: str | None = None
    remote_short_id: str | None = None
    upload_url_ref: ArtifactRef | None = None  # resumable session (dry-run: intent record)
    intent_record_ref: ArtifactRef | None = None  # auditable intent before execution (§4)
    dry_run: bool = True
    uploaded_videos: dict[str, str] = Field(default_factory=dict)


class DeliveryVerificationRequest(BaseRequest):
    capability: Capability = Capability.DELIVERY_VERIFICATION
    remote_video_id: str
    expect_visibility: str = "private"


class DeliveryVerificationResult(BaseResult):
    processing_state: str = "unknown"
    privacy_state: str = "unknown"
    disclosure_state: str = "unknown"
    caption_state: str = "unknown"
    complete: bool = False


class RetentionRequest(BaseRequest):
    capability: Capability = Capability.RETENTION
    scope: str  # job | expired | deletion_request
    target_id: str | None = None


class RetentionResult(BaseResult):
    removed_artifacts: tuple[str, ...] = ()
    retained_artifacts: tuple[str, ...] = ()  # still referenced elsewhere
    audit_ref: ArtifactRef | None = None
