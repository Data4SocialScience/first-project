# Owner Media Ingestion & Pinned Inserts

The pipeline allows content owners to insert their personal photos and video clips at designated points throughout the video (brief §5.8).

---

## 1. Media Library & Rights Ingestion

Before media can be referenced in an edit, it must be ingested into the owner media library:
- **Analysis**: Video and photo files are analyzed using `ffprobe` to determine duration, resolution, frame rate, pixel format, orientation, and audio streams.
- **Rights & Consent**: Every ingested item carries a `RightsRecord`:
  - `owner_authored`: True if created by the channel owner.
  - `consent_status`: Must be `verified` if identifiable individuals are featured.
  - `commercial_use_status`: Must be `cleared` for production publication. Fixture media defaults to `unverified` which triggers `publishing_blocked=true`.

---

## 2. Durable Anchoring Hierarchy

Insert requests attach to durable anchors rather than literal script text or unstable absolute timestamps:
1. `ScriptSegmentAnchor(script_segment_id)`: Primary anchor. Remains bound to the specific speech concept even if timings expand or contract.
2. `SceneAnchor(scene_id)`: Attaches to a numbered scene in the shot plan.
3. `SemanticAnchor(description)`: Content-matched to a script idea and confirmed during human review.
4. `TimecodeAnchor(timestamp_s)`: Absolute time offset; **only permitted after final narration timings have been frozen**.

---

## 3. Pinned Inserts Rule: Never Dropped, Moved, or Covered

Pinned inserts represent non-negotiable owner intent:
- **Placement**: Realized on dedicated overlay tracks (`V2` / `V3`) above base B-roll and avatar streams.
- **Coverage Check**: Edit QC verifies that no subsequent clip or graphic layer obscures an active pinned insert.
- **Timing Reconciliation**: If pacing adjustments occur during voice synthesis, pinned inserts move with their anchor segment.
- **Conflict Handling**: If a script rewrite eliminates an anchor segment, the compiler **blocks with an unresolvable conflict**. The pipeline will never silently delete, re-anchor, or truncate a pinned insert.
- **Review UI Invariance**: Edits attempted in the review UI that target pinned inserts return HTTP 409 Conflict.

---

## 4. Visual Treatments & Audio Handling

### Visual Treatments
- `full_frame`: Cuts away from the talking head / B-roll to display the owner media across the full frame.
- `pip` (Picture-in-Picture): Displays the media in a corner overlay window with defined scaling and margins.
- `split_screen`: Splits screen horizontally or vertically.
- `blur_fill`: When media aspect ratio does not match output format (e.g. vertical phone photo in a 16:9 master), generates a Gaussian-blurred background fill.
- `pan_zoom`: Applies a smooth push-in or Ken Burns drift across still photos.

### Audio Handling
- `mute`: Media audio stream is discarded.
- `duck_under_narration`: Media ambient audio is played at lower gain under dialogue.
- `clip_audio`: Owner's spoken dialogue on camera becomes the primary audio, and background music is ducked accordingly.
