---
name: essa-integration-report
description: "New developer Essa's 2026-11-08 content-pipeline + avatar integration report — where it is, repo mapping, what it claims, what was verified 2026-11-09"
metadata:
  node_type: memory
  type: project
  originSessionId: 46f0b7ca-ba27-452c-8146-fadfacb043eb
  modified: 2026-11-08T21:41:25.878Z
---

Report: E:\content-engine\archive\documents\Review_by_essa_content_pipeline_avatar_PROJECT_WORK_AND_INTEGRATION.md (read via Bash cat; Read tool blocks paths outside cwd). Its relative links (content-engine-video-pipeline/, talking-avatar-engine/, AVATAR_VIDEO_PRODUCT_RESEARCH_PLAN.md) do not exist next to it — they point to the developer's own workspace.

Local repo mapping: talking-avatar-engine = E:\content-engine\archive\avatar_screen (HEAD 754daa9); content-engine-video-pipeline = E:\content-engine\archive\content-engine-full-pipeline\video_pipeline (HEAD 6e12bd6). As of 2026-11-09 both local and GitHub main equal those HEADs, so the developer's supplied-narration code, ffprobe fix and tests are NOT pushed.

Report's key claims: supplied-narration path added; offline QC fails true peak +0.9 dBFS (renderer uses single-pass loudnorm TP=-1 then aresample, no limiter; QC allows ≤ -0.5); ffprobe Linux bug (ffmpeg.py replaces "ffmpeg.exe" only) — confirmed in code; next step = offline fake-backed adapter around AvatarRequest/AvatarResult + src/lipsync/pipeline_bridge.py (single-scene only).

Not mentioned by the developer: a single-scene lipsync adapter (src/vp/adapters/lipsync_avatar.py) was built 2026-10-17 and reverted on main; it survives on local branch `parked/lipsync-integration` (b14772d, 67f9d23, 4ea7336) — pushed to GitHub on 2026-11-09 at the owner's request. It branches from old main fb4f552 (Oct 17), so it must be ported onto current main. Related: [[video-pipeline-evaluation]], [[avatar-pipeline-goal]].
