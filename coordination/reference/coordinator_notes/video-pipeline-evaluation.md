---
name: video-pipeline-evaluation
description: "2026-09-25 independent evaluation of content-engine-full-pipeline/video_pipeline @300feb2 — where deliverables live, headline findings, how the eval clones are set up"
metadata:
  node_type: memory
  type: project
  originSessionId: af358656-df75-4abc-adcd-1973fe4fc755
  modified: 2026-09-25T10:40:54.713Z
---

Evaluated `E:\content-engine\archive\content-engine-full-pipeline\video_pipeline` HEAD 300feb2 on 2026-09-25 per `..\EVALUATION_BRIEF.md`. Deliverables in `content-engine-full-pipeline\evaluation\` (EVALUATION_REPORT.md, findings.json [28], evidence/, method.md, verification_log.md). Clones: `evaluation\clone` (pure HEAD) and `evaluation\wt` (HEAD + untracked `src/vp/media/` copied from subject).

Headline: `src/vp/media/` (renderer) never committed — `.gitignore` `media/` rule — so HEAD can't import; tests pass only on dev disk. CRITICAL: no spend control in paid-call path (run_id None skips approval gate; kill switch/budget never consulted). Pipeline hard-codes adapter ids (profile ignored); QC black/freeze/silence inert (`-loglevel error`); QC never gates; approvals self-granted; burned captions show raw `\k0` ASS markup; external adapters fail their own result contracts.

**Why:** owner is about to approve M4.5 spend; these block it.

**How to apply:** reuse `evaluation\evidence\scripts\` (ev.sh logger, harness.py, netguard, probes) for any re-verification after fixes; related [[content-engine-evaluation]] (earlier repo, same owner rules).
