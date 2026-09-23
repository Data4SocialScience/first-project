# Capability Contracts and Data Models

This codebase defines strictly versioned, typed Pydantic models for all capability boundaries (brief §5.4). Orchestration and adapters exchange structured metadata, IDs, SHA-256 hashes, and tenant-scoped artifact references—never raw media bytes.

All contracts inherit from frozen base models with `extra="forbid"` to guarantee deterministic hashing and serialization.

---

## 1. Core Contract Primitives

### 1.1 `ArtifactRef`
Large payloads (audio files, video clips, still images, subtitle files, and JSON plans) are stored in the object store and cross boundary lines as references:

```python
class ArtifactRef(BaseModel):
    artifact_id: str  # Format: art_<hex12>
    tenant_id: str  # Tenant boundary
    object_key: str  # Opaque storage key
    sha256: str  # Content digest hex
    media_type: str  # MIME type (e.g. video/mp4, audio/wav, application/json)
    size_bytes: int | None  # Optional byte length
```

### 1.2 Non-Pass Metric States
QC evaluation stages must never fake a metric (brief §5.12). When a property cannot be measured with confidence, it must declare an explicit non-pass status:
- `NOT_EVALUATED`: Check was skipped or not triggered by profile policy.
- `UNAVAILABLE`: Measurement tool or library (e.g. ebur128, face detector) was not present or failed to execute.
- `UNLICENSED`: Model weights or assets lack commercial-use authorization.
- `LOW_CONFIDENCE`: Signal noise or insufficient sample frames prevented reliable scoring.

### 1.3 Cost & Usage Accounting
External mutations and synthetic operations record cost evidence:
```python
class CostUsage(BaseModel):
    amount_minor: int  # Amount in smallest currency unit (e.g. cents)
    currency: str  # ISO currency code (e.g. "USD")
    billing_unit: str  # Unit of measure (e.g. "character", "second", "frame")
    evidence: str  # Source of accounting (e.g. "provider_api_reported", "estimated_local")
```

---

## 2. Capability Contracts Index (31 Typed Pairs)

Each capability pair defines a request and a result:

| Capability | Request Contract | Result Contract | Primary Artifacts |
|---|---|---|---|
| `RESEARCH` | `ResearchRequest` | `ResearchResult` | JSON source URLs, excerpts, claim citations |
| `EVIDENCE_REVIEW` | `EvidenceReviewRequest` | `EvidenceReviewResult` | Claim-to-source mapping & risk report |
| `BRIEF_NORMALIZATION`| `BriefNormalizationRequest`| `BriefNormalizationResult` | Normalized brief document |
| `SCRIPT` | `ScriptRequest` | `ScriptResult` | Script segments with durable segment IDs |
| `SCRIPT_REVIEW` | `ScriptReviewRequest` | `ScriptReviewResult` | Script review annotations & tone score |
| `SHOT_PLANNER` | `ShotPlannerRequest` | `ShotPlannerResult` | Scene shot list with durable scene IDs |
| `ANIMATIC` | `AnimaticRequest` | `AnimaticResult` | Low-cost timing animatic preview |
| `VOICE` | `VoiceRequest` | `VoiceResult` | Master speech audio & word-level timing map |
| `AVATAR` | `AvatarRequest` | `AvatarResult` | Talking-head video stream, alignment offset |
| `STOCK_BROLL` | `StockSearchRequest` | `StockSearchResult` | Candidate video clips with licence records |
| `VIDEO_GENERATION` | `VideoGenerationRequest` | `VideoGenerationResult` | Generated video clip (synthetic disclosure flagged) |
| `IMAGE_GENERATION` | `ImageGenerationRequest` | `ImageGenerationResult` | Generated still image |
| `OWNER_MEDIA_INGEST`| `OwnerMediaIngestRequest` | `OwnerMediaIngestResult`| Imported media, ffprobe metadata, rights record |
| `ASSET_MATCHING` | `AssetMatchingRequest` | `AssetMatchingResult` | Ranked script moment-to-asset matches |
| `GRAPHICS` | `GraphicsRequest` | `GraphicsResult` | Rendered overlays, lower-thirds, title cards |
| `CAPTIONS` | `CaptionsRequest` | `CaptionsResult` | Formatted ASS / SRT subtitle streams |
| `MUSIC` | `MusicRequest` | `MusicResult` | Background music bed track & loudness profile |
| `SFX` | `SFXRequest` | `SFXResult` | Sound effect audio clips at transition markers |
| `EDIT_PLANNER` | `EditPlannerRequest` | `EditPlannerResult` | Schema-validated edit plan |
| `REFRAMING` | `ReframingRequest` | `ReframingResult` | Subject-tracking framing coordinates (9:16) |
| `TIMELINE_COMPILER`| `TimelineCompilerRequest`| `TimelineCompilerResult`| Canonical Timeline v1 document |
| `RENDERER` | `RenderRequest` | `RenderResult` | Rendered MP4 proxy or master video |
| `TIMELINE_INTERCHANGE`| `InterchangeExportRequest`| `InterchangeExportResult`| OTIO bundle & unsupported_features.json |
| `TECHNICAL_QC` | `TechnicalQCRequest` | `TechnicalQCResult` | Stream analysis, silence, freeze, ebur128 |
| `VISUAL_AVATAR_QC` | `VisualAvatarQCRequest` | `VisualAvatarQCResult` | Lip-sync, jitter, mouth/teeth fidelity |
| `EDIT_QC` | `EditQCRequest` | `EditQCResult` | Gap check, clip reuse, insert pinning integrity |
| `POLICY_COMPLIANCE`| `PolicyComplianceRequest`| `PolicyComplianceResult`| Synthetic disclosure & commercial clearance |
| `METADATA` | `MetadataRequest` | `MetadataResult` | Title, description, tags, chapter markers |
| `THUMBNAIL` | `ThumbnailRequest` | `ThumbnailResult` | 16:9 and 9:16 thumbnail image files |
| `PUBLISHING` | `PublishRequest` | `PublishResult` | Dry-run intent or remote YouTube video ID |
| `DELIVERY_VERIFY` | `DeliveryVerifyRequest` | `DeliveryVerifyResult` | Remote video processing & privacy confirmation |

---

## 3. Canonical Domain Models

### 3.1 `Timeline` (v1)
The deterministic timeline contains:
- `timebase`: Global FPS, resolution (`width`, `height`), aspect ratio (`16:9` or `9:16`).
- `tracks`: Named video (`V1`, `V2`, `V3`), audio (`A1`, `A2`), music, and caption tracks.
- `video_clips`: Video elements with `timeline_start_s`, `timeline_duration_s`, `source_in_s`, `crop_fit` (`cover`, `contain`, `blur_fill`, `reframe`), and transforms.
- `audio_clips`: Dialogue, music, and SFX elements with `gain_db`, `fade_in_s`, `fade_out_s`, and `duck_under_speech`.
- `caption_clips`: Subtitle entries with start/end timestamps and word-level karaoke lists (`CaptionWord`).
- `transitions`: Cuts, cross-dissolves, dips to color, slides, or zooms bridging video clips.
- `pinned_inserts`: Preserved owner media attachments locked to durable anchors.

### 3.2 Durable Anchors & Pinned Inserts
Owner media attaches to the timeline via resolution priority:
1. `ScriptSegmentAnchor(script_segment_id="...")`: Anchored to a durable script section; survives re-timing.
2. `SceneAnchor(scene_id="...")`: Anchored to a durable shot-plan scene.
3. `SemanticAnchor(...)`: Matches a described topic or moment.
4. `TimecodeAnchor(...)`: Explicit freeze-timecode fallback (only allowed after narration timings are frozen).

### 3.3 Rights Record
Every asset carries rights attribution:
- `owner_authored` (boolean)
- `licence_type` (e.g. "CC-BY-4.0", "royalty-free", "all-rights-reserved")
- `attribution_required` (boolean)
- `consent_status` ("verified", "unverified", "not_applicable")
- `commercial_use_status` ("cleared", "non_commercial_only", "unverified")
