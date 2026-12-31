---
name: avatar-pipeline-goal
description: "The end goal (automated YouTube video pipeline) and why avatar model selection is the gating step, with test status as of 2026-09-21"
metadata: 
  node_type: memory
  type: project
  originSessionId: cebe35ed-53ca-44ce-bfb2-96991fa511b8
  modified: 2026-09-26T04:52:24.696Z
---

Goal: an automated YouTube pipeline — client idea → AI script → approval → ElevenLabs voiceover → footage → edit → render → publish via the YouTube API. Avatar generation is one stage but the gating one: talking segments of 20–60 s fill most screen time and carry most of the cost. Target is HeyGen-class quality below HeyGen's cheapest API rate of $0.60/min (Avatar III Digital Twin).

Two avatar tracks, ranked separately: Track L "record once, re-sync many" (MuseTalk 1.5 / LatentSync 1.6 / InfiniteTalk V2V on consented footage — the main bet) and Track P photo-to-video (LongCat 1.5, SoulX-FlashHead Pro, EchoMimicV3-Flash, StableAvatar).

**Why:** the pipeline's cost model, footage stage and the repairs to [[content-engine-evaluation]] (fake metrics, no auth/consent/deletion, dry-run publish) all depend on which avatar method wins, so hardening the pipeline before that is wasted work.

**How to apply:** evaluation order is free HF Spaces screening → ~$10 rented GPU for 20/40/60 s takes (GPU-seconds per video-second, rejection rate, cost per accepted minute vs $0.60) → pick primary path with HeyGen as per-scene fallback → then build. Harness: E:\content-engine\archive\avatar_screen (Phase 0 preflight + quick_test/ for direct Space calls; the owner considers the full harness over-engineered — keep new work minimal).

**Gradio payload trap (2026-09-25):** five LivePortrait "Space is broken" failures were really a client bug — a `gr.Video` input must be `{"video": handle_file(path), "subtitles": None}`, not a bare file; `gr.Image` takes handle_file directly. Always build payloads from view_api's declared `python_type`. With that fixed, `innoai/LivePortrait` works: Round 6 animated the owner portrait convincingly (blinks, subtle head motion, background intact) but the Space caps output at 1280×720 and writes 30 fps containers regardless of the driver.

Summary document of all screening results: `E:\content-engine\archive\avatar_screen\FINDINGS.md` (2026-09-22) — keep it updated as tests continue. Owner scores so far: MuseTalk via Spaces **2/10**, LatentSync legacy via fffiloni **8/10**. Decisive proof the MuseTalk Spaces are broken: given MuseTalk's own demo clip with the official bbox_shift=-7, the mouth still stayed shut. No running Space serves LatentSync 1.6 (the 1.6 Spaces are paused or build-error), so 1.6 and upstream MuseTalk need the rented GPU. Standard test set now fixed: `quick_test/inputs/prepared/own_video_160f_25fps.mp4` (160 frames = 6.40 s, a multiple of LatentSync's 16-frame chunk) + `urdu_audio_6p40_16k.wav`; reuse it for every future test. Owner's focus from 2026-09-22 is Track P (picture-to-video); remaining Track L models are deferred.

**Both MuseTalk Spaces run a modified pipeline** (2026-09-21): their bundled `musetalk/utils/preprocessing.py` says upstream DWPose/mmpose lower-face refinement is replaced by an S3FD heuristic because mmcv has no wheel for ZeroGPU's PyTorch; the Space's own return text says "ZeroGPU mode uses S3FD lower-face estimation". bbox_shift=0 and bbox_shift=5 both produced a closed, soft mouth with no teeth, so MuseTalk-on-Spaces is rejected as a route while MuseTalk itself stays untested — retest upstream (with DWPose) on the rented GPU. Check every other Space for the same kind of substitution before spending quota on it.

**Owner decision (2026-09-22):** the owner judges both MuseTalk and LatentSync (fffiloni Space) as failed so far and is developing avatar generation separately; it will be plugged into the pipeline only once the owner approves it. Do not steer conversations back to avatar testing — focus on the main pipeline harness, whose build brief lives at C:\Users\L14\Documents\Codex\BUILD_BRIEF_video_pipeline.md.

Findings so far (2026-09-21): HF free tier ≈5 min GPU/day, PRO 40 min (overage auto-bills prepaid credits, so keep balance $0). Talsayhi/musetalk-1-5-minimal returned a valid 1920×1088 file but the mouth stayed shut — that Space hardcodes bbox_shift=0/extra_margin=10; henrybit/musetalk-1-5 exposes those parameters (reservation ≈45+18×seconds). multimodalart/SoulX-FlashHead fails with a CUDA kernel error (stale Space, not the model). Official LongCat demo is hard-capped at 125 frames = 5 s and reserves 480 s effective (xlarge). BadToBest/EchoMimicV3 does contain echomimicv3-flash-pro/ weights. Owner's content is Urdu — test in Urdu, since MuseTalk's docs only claim Chinese/English/Japanese.
