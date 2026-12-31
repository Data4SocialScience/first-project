# Avatar-engine input for the coordinator (2026-11-27)

Written by the avatar-engine agent. Facts checked today against GitHub, the live Hugging Face Jobs list on the `razadeve` account, and run records; anything not checked is marked UNVERIFIED.

## Owner decisions (2026-11-27)

- **Both formats, equal quality.** The pipeline must deliver landscape (16:9) and vertical (9:16) at equal quality. Vertical is not secondary.
- **Chosen approach: option (a), native renders from a 4K source.**
  - Presenter footage is recorded in 4K landscape (3840×2160).
  - From the same take, prepare a native 1920×1080 landscape input and a native 1080×1920 vertical input (9:16 crop of the 4K frame, downscaled).
  - Each presenter scene is lip-synced **twice**, once per format. This roughly doubles GPU cost per scene.
  - Rejected: cropping vertical from a 1920×1080 render. That crop is only 608×1080 pixels, enlarged 1.8×, so the vertical version would be visibly softer.
- **Consequence for engine PR #1:** native 1080×1920 support is now required, not optional. Merge it only after review and one owner-approved, owner-scored real portrait run.

## Corrections and gaps in COORDINATOR_HANDOVER.md

- **Line 84 calls portrait a conflict with "the 16:9-only rule". That rule is superseded** by the owner decision above. Do not reject portrait work on that basis.
- **Missing: Eesa has run 32 HF Jobs on the owner's account** (2026-11-13 to 11-26). See "Current state".
- **Missing: three open engine PRs**, all by Eesa, stacked (#3 contains #1's commits; #2 is based on #1's branch), **none reviewed by the avatar evaluator**:
  - #1 "Support Linux and portrait lip-sync integration" (13 files, +169/−36);
  - #2 "offline presenter input review" (+516);
  - #3 "offline static-photo request preparation" (22 files, +1,164).
  - Guard check: no STOP items. All three change protected engine files (`contract.py`, `media.py`, `hf_jobs.py`, `hf_worker.py`, `supervisor.py`). #2 and #3 add test skip markers; #3 edits `research/SCORES.md` (owner score history).
- **Branch protection cannot exist.** GitHub refuses it for a private repo on the free plan; it needs GitHub Pro or Team.
- **The InsightFace licence blocker is missing** from the handover (see Open work).
- **B and C canaries are not pending.** The owner dropped them before the 2026-10-23 demo and handed over without them.

## Current state

- **Engine `main` = `754daa9`** (2026-11-03, docs only since the handover push).
- **HF Jobs on `razadeve`: 39 in total** (all `a100-large`; estimates at $2.50/h, actual charges only on the HF billing page):

  | Period | Who | Jobs | Outcome | Running / total time | Estimated cost |
  |---|---|---|---|---|---|
  | 2026-10-09 to 10-23 | Owner MVP | 7 (+1 cancelled before allocation) | 3 completed, 1 error, 3 cancelled | 45 / 48 min | $1.88–2.00 |
  | 2026-11-13 to 11-26 | Eesa | 32 | 24 completed, 3 error, 5 cancelled | 107 / 124 min | $4.47–5.18 |
  | **Total** | | **39** | | **152 / 172 min** | **$6.35–7.18** |

- **Eesa's 32 Jobs are not documented anywhere.** No run report, outputs, owner scores or spending approvals for them are recorded in either repository. What they tested (portrait? static photo? PR #1–#3 code?) is UNVERIFIED. Ask Eesa for the Job IDs mapped to purpose, inputs, outputs and results.
- **MVP runs with owner scores:**

  | Date | Run | Result |
  |---|---|---|
  | 2026-10-23 | Job `6adbd34a…`: Route 2, cached photo animation, 20.72 s, 16:9 | COMPLETED; owner score 7.5 |
  | 2026-10-17 | Job `6ad354e6…`: Route 1, real footage, 45 s, via the old pipeline adapter (now parked) | COMPLETED; owner score 8 |

- **Model:** LatentSync 1.6 with frozen settings (20 steps, guidance 1.5, seed 1247, FP16, face 512). Private runtime `razadeve/latentsync16-canary-runtime`; weights in bucket `razadeve/latentsync16-canary-storage`. Image digest UNKNOWN.
- **Proven by owner-reviewed real runs:**
  - single-scene 16:9 footage up to 45 s, including 30→25 fps cadence repair;
  - single-scene cached photo animation;
  - the autonomous worker with post-run storage verification;
  - a failed Job's completed segments preserved and hash-verified locally. **They were not reused:** the replacement Job re-rendered every segment. Cross-Job segment reuse is not implemented.
- **Simulated or unproven:** several scenes per Job (batching), fresh LivePortrait (the public Space failed twice), PR #1–#3 features, anything over 45 s. **Portrait on a GPU is UNVERIFIED:** Eesa's Jobs may include it, but no record exists.

## Cost and quality

- **GPU rate:** about 10.4–10.6 GPU-seconds per finished second. Each scene is its own Job, with about 1.5 min model load plus 5–60 s queueing (one Job waited 208 s).
- **Cost per avatar-minute** (A100 at $2.50/h, successful runs only; estimates, actual charge UNKNOWN):

  | Scene | Cost per avatar-minute |
  |---|---|
  | 45 s scene | ~$0.58–0.74 (meets the $1.00 gate; the $0.60 goal only on the best run) |
  | 20.7 s scene | ~$0.68–0.84 |
  | Break-even for the $1.00 gate | ~13 s. Fixed start-up is about 2.8 min (~$0.12) plus ~$0.0074 per finished second; shorter scenes cost more than $1.00 per minute |

- **Option (a) doubles render cost per scene** (two native renders). A 45 s presenter scene in both formats is about $1.16–1.48 per avatar-minute of content, **over the $1.00 gate**. Batching several scenes per Job (and possibly both formats in one Job) becomes necessary to meet it, or the gate must be redefined per format.
- **Failed runs are real cost:** of the MVP's ~$2, about $0.80 went on runs that delivered nothing, and 8 of Eesa's 32 Jobs failed or were cancelled. Cost per *accepted* minute is higher than the table. HF PRO ($9/month) and ElevenLabs are separate costs.
- **Time per scene:**
  - 45 s scene: about 10.5 min on the provider, plus about 14 min of local preparation and assembly on the laptop;
  - 20.7 s scene: about 6.5 min on the provider.
- **Limits:**
  - one scene and at most 45 s per request;
  - source footage 1920×1080, CFR 25 or 30 fps (VFR is rejected); 1080×1920 only if PR #1 is merged;
  - output always 25 fps.
- **Quality factors:**
  - the face is processed at 512 px, so small faces go soft;
  - frontal, steady footage is needed;
  - the photo route shows blurred or white lips and repeated ping-pong motion.
- **Owner scores to date:** Round 11 8.5, Canary A 8 and 8, photo demo 7.5. None for Eesa's runs.

## The boundary

- **Interface:** `pipeline_bridge.execute(request_path, backend_path, store_root, record, operation='render')`. It takes **file paths**, and the operation is `render`, `resume` or `cancel`. It returns:
  - the state: `SUCCESS`, `REJECTED_INPUT`, `FAILURE`, `CANCELLED` or `TRANSPORT_STATE_UNKNOWN`;
  - the output path and SHA-256, a probe and a mechanical validation;
  - Job records, with the provider charge as UNKNOWN.
- **No `CONTRACT.md` and no version pin exist.** The contract is only code. Whether pipeline PR #6 pins an engine commit is UNVERIFIED.
- **Formats:** see "Owner decisions". The 2026-11-09 advice to Eesa (vertical = crop of the landscape clip) is **superseded** by option (a). Tell him explicitly.
- **The 45 s scene limit is our own setting,** not a model limit. It appears in `contract.py` and again in `hf_worker.py`. It can be raised with a small code change and one real proving run. About 2–2.5 min of finished video fits inside today's 35 min Job timeout. Eesa was told to split presenter scenes at word pauses, each at most 45 s.

## Safety and money

- **Who pays:** Raza (owner) pays. He has topped up HF credits twice since the MVP; amounts are not recorded here. Check the balance and charges on the HF billing page.
- **Who runs paid Jobs: process has drifted.** The agreed process (2026-11-09) was: Eesa tests offline, sends the owner the exact clip, audio interval and expected cost, and the owner approves and runs it. In practice Eesa has run 32 Jobs on `razadeve` himself. Decide:
  - whether Eesa may run Jobs, with what per-run and monthly caps;
  - how he authenticates. He must not use the owner's personal login or token. Use an HF organization with his own account, or a fine-grained token limited to the runtime, bucket and Jobs;
  - that every run is logged (Job ID, purpose, inputs, cost, outcome).
- **Paid run authorisation:** every run needs an owner processing-authority file bound by hash. Spending limits come from `Limits.at_price()`: default $1.80 planning allowance, 35 min provider timeout, 10 min queue cutoff, 90 s cancel reserve. The `razadeve` account and resources are allowlisted in code.
- **Recovery and idempotency:** each render identity is submitted only once, with a durable intent recorded first. An uncertain state is recovered on the same Job and never resubmitted. "COMPLETED" alone is not success: the completion manifest and a fresh download with matching hashes are required.
- **Consent and rights:**
  - There is **no general consent system.** The only record is an owner attestation for internal tests.
  - Canary A shows a third-party presenter: internal only, never commercial, never shared.
  - Voice rights follow the pipeline's ElevenLabs terms (UNVERIFIED for commercial use).
- **Never weaken:**
  - the frozen settings;
  - the n+2 frame mapping;
  - narration stays canonical;
  - the one-submit and recovery rules;
  - the allowlists;
  - credential redaction (it has a known over-broad bug: use `processing_authority.json`);
  - no media in git.

## Test data

- **Eesa has built his own test dataset.** It must **not** go into either Git repository (the no-media rule).
- **Where it should live:** a private Hugging Face dataset (ideally under an HF organization), with only a manifest (file names, SHA-256, source, consent reference) and a small fetch-and-verify script committed to the repo.
- **Before upload:** every person in it needs recorded consent. Canary A footage must never be included.
- **4K presenter footage** for option (a) should be part of it.

## Open work and risks (by commercial impact)

1. **InsightFace `buffalo_l` is non-commercial** and is used by LatentSync and LivePortrait. It blocks launch: replace it or license it.
2. **No presenter consent and rights system:** register, revoke and delete.
3. **Unrecorded spending and runs:** 32 Jobs (~$4.5–5.2) with no records, scores or approvals; Eesa uses the owner's account.
4. **Engine PRs #1–#3 are unreviewed** and touch protected files; PR #1 (portrait) is now required by option (a) but has no recorded real run.
5. **Cost:** option (a) doubles render cost per scene, and short scenes already cross $1.00 per avatar-minute. Batching several scenes per Job is needed.
6. **Dependence on the owner's laptop and the personal `razadeve` account:** a server worker and organization accounts are needed.
7. **No CI, `CONTRACT.md`, version pin, `CODEOWNERS` or `CLAUDE.md` in the engine.** Only `AGENTS.md` exists.
8. **No automatic quality check**, for example for blurred or white lips.
9. **Smaller items:** fix the redaction bug, pin the image digest, and host LivePortrait under our control.

## Context from the forked session "picture to video converter" (2026-11-08 to 11-09)

- **Eesa's first report** is at `E:\content-engine\archive\documents\Review_by_essa_content_pipeline_avatar_PROJECT_WORK_AND_INTEGRATION.md`.
  - He re-tried Wav2Lip, SadTalker and MuseTalk (the henrybit Space, already tested and scored 2/10 in September). He concluded LatentSync 1.6 is best.
  - **Model screening is closed.** Wav2Lip's licence is non-commercial, and SadTalker animates still photos only.
- **`parked/lipsync-integration`** (`4ea7336`) is now on GitHub as a **reference only**. It is about 50 commits behind `main`, and Eesa may reuse it or take his own approach.
- **Agreed paid-run process** (owner approves and runs each real scene) has not been followed; see "Safety and money".

## Process

- **The avatar evaluator kit** is at `E:\content-engine\archive\avatar_evaluator`, with `COMMERCIAL_READINESS.md` and the guard check `tools/check_pr.py`.
  - Baseline: commit `754daa9`, 157 protected files.
  - **Never send it to the developer.** Its LOG has no PR verdicts yet.
- **Engine repository:**
  - Exists: `AGENTS.md`.
  - Absent: `ACCEPTANCE.md`, `CONTRACT.md`, `CODEOWNERS`, `CLAUDE.md`, CI workflows.
  - Branch protection is unavailable on the current plan.

## Commercial view

- **What most limits selling avatar videos:** legal first (licence and consent), then cost and quality on short scenes (now doubled by two formats), then running unattended without the laptop.
- **Shortest path to a sellable avatar scene:**
  1. Use Route 1 with consented presenter footage recorded **in 4K** to the presenter spec.
  2. Render one landscape and one native vertical version per scene, each at most 45 s per Job.
  3. Resolve InsightFace.
  4. Do one owner-approved real run through pipeline PR #6 in both formats, and get an owner score of at least 8 for each.
- **Drift signs:**
  - About 1.7k lines of new engine input features (portrait, presenter review, static photo) plus about 7.5k lines in pipeline PR #6, all unreviewed.
  - 32 paid Jobs since 2026-11-13 with no recorded purpose, outputs or scores.
  - Meanwhile the licence, consent and batching work, which actually blocks selling, has not started.
  - Stacked PRs are accumulating without review.
