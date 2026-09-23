# Avatar Integration Boundary

Avatar generation models are developed and evaluated outside this repository. This codebase provides the avatar capability contract, a permanent test placeholder adapter, an adapter template, and integration hooks so an externally developed avatar service can plug in by configuration alone (brief §5.6, §9 M5).

---

## 1. Architectural Boundaries

- **No Avatar R&D in Pipeline**: Open avatar models (such as MuseTalk, LatentSync, InfiniteTalk) are not trained, built, or evaluated directly within this repository.
- **Pluggable Visual Layer**: An avatar is merely one pluggable video source alongside stock B-roll and AI footage. The pipeline functions end-to-end without a live avatar generator.
- **Audio Authority**: Final narration audio is synthesized first and serves as the single audio authority. Provider-returned audio is captured for analysis, but the pipeline mix uses the canonical narration file.
- **Continuity Groups**: Talking-head scenes share a `continuity_group_id`. If an avatar generation step fails quality checks, fallback logic cannot replace a single scene with a visibly different character model; fallback applies across the entire continuity group.

---

## 2. Avatar Request & Result Contract

### Request (`AvatarRequest`)
- `identity_ref`: Artifact reference to character reference portrait or video embedding.
- `audio_ref`: Canonical narration audio artifact.
- `timing_ref`: Word-level alignment timestamps.
- `continuity_group_id`: Group identifier ensuring consistent look across scenes.
- `aspect_ratio`: Target aspect ratio (`16:9` or `9:16`).
- `framing`: Shot framing (`close_up`, `medium`, `bust`).

### Result (`AvatarResult`)
- `video_clip`: Rendered video artifact containing synthesized talking head.
- `returned_audio`: Optional provider audio stream (archived, not mixed).
- `alignment_offset_s`: Measured latency offset between audio and lip movement.
- `metrics`: Visual QC scores (lip-sync score, identity similarity).

---

## 3. Integration Paths

### 3.1 Permanent Placeholder (`placeholder_avatar`)
- Shipped builtin adapter (`vp.adapters.builtins.media_adapters:PlaceholderAvatar`).
- Generates a local, deterministic synthetic presenter card using FFmpeg test sources with animated speech indicators.
- Permanent fixture for offline testing, CI, and local demos.

### 3.2 Hosted Commercial Provider
- Connects over outbound HTTPS via `ProviderHTTPClient`.
- Requires an owner run-approval record and budget reservation.

### 3.3 Remote GPU Worker / Dedicated Pod (M5)
- Local worker sends an asynchronous task over outbound HTTPS to an inference endpoint running on a rented GPU pod.
- Protocol operations: `submit(prompt/audio) -> job_id`, `status(job_id) -> state`, `fetch(job_id) -> video_artifact`, `cancel(job_id)`.
- The pod never connects inward to the local machine or Temporal server.
