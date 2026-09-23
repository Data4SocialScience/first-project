# Coding-agent build brief: modular automated video pipeline

You are the lead engineer for a new codebase. Read this entire brief before modifying the filesystem. It defines product scope, architectural boundaries, safety gates, milestones and completion criteria. You own micro-level implementation choices (file layout, naming, libraries, helper abstractions, internal patterns) unless this brief fixes them explicitly. Record every non-obvious trade-off as an ADR. Do not silently weaken or reinterpret a macro requirement.

Work autonomously through the milestones. Do not stop after writing a plan or scaffolding. Implement, run the relevant checks, inspect the results, correct failures, update the documentation, review the diff, and continue while the next work is safe and ungated. Stop only for a listed human gate (section 10), a genuine blocker, a paid or external action requiring approval, or a product decision that would materially change scope.

## 0. Git identity

Use the Git identity already configured on this machine. Check it with `git config user.name` and `git config user.email` from inside the new repository. Never invent an identity and never change the existing Git configuration. If either value is missing, initialize and scaffold the repository, then report `GIT_IDENTITY_REQUIRED` before committing.

## 1. Repository bootstrap: the first mutation

Default repository path:

```text
C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline
```

The first filesystem mutation after creating the directory must be Git initialization.

1. Resolve the absolute path and confirm it is not `C:\Users\L14\Documents\content-engine`, `C:\Users\L14\Documents\Codex\avatar_screen`, or a descendant of either.
2. Check whether the target is already inside another Git worktree.
   - If its detected Git root differs from the target, stop with `WORKSPACE_INSIDE_EXISTING_REPOSITORY`.
   - If the target is already its own Git root, preserve and reuse it. Do not reset, clean, reinitialize or overwrite existing work.
   - Otherwise run `git init -b main`. If unsupported, run `git init` and then `git branch -M main`.
3. Confirm that `user.name` and `user.email` resolve from the existing Git configuration (section 0). Do not set them yourself.
4. Do not add a remote, push, publish, open a pull request, use Git LFS, rewrite history or modify global Git configuration.
5. Before accepting media, downloading weights or generating output, create a defensive `.gitignore` that excludes at least:
   - `.env` and `.env.*` (except a sanitized `.env.example`), credentials, keys, tokens and local secret-store files;
   - owner inputs and the owner media library, generated audio/video/images, review media and private blind-review mappings;
   - model weights, checkpoints, caches, virtual environments, `node_modules`, build products and temporary files;
   - local database and object-store data.
6. Create `.gitattributes` with deterministic text line-ending rules suitable for Windows development and cross-platform CI.
7. Save this brief verbatim as `docs/00-build-brief.md`. The source copy is `C:\Users\L14\Documents\Codex\BUILD_BRIEF_video_pipeline.md`.
8. Create a concise repository-root `AGENTS.md` containing the actual build, test, lint, type-check, migration, local-service and safety commands. Keep durable operating rules there; keep detailed architecture in `docs/`.
9. Create `PLANS.md` as the living execution plan and `STATUS.md` as the honest capability matrix.
10. The first commit may contain only the brief, `.gitignore`, `.gitattributes`, `README.md`, `AGENTS.md`, `PLANS.md`, `STATUS.md`, `WORKLOG.md`, `CHANGELOG.md` and the documentation/ADR skeleton.

Before each commit:

- inspect `git status --short` and the staged diff;
- scan staged text for secrets;
- verify that no media, weights, generated artifacts or private review mapping is staged;
- stage explicit paths instead of blindly running `git add .` once sensitive files exist;
- run the checks appropriate to that change.

Make small, meaningful local commits. Tag completed milestones `m0`, `m1` and so on only after their acceptance checks pass. Never describe uncommitted or untested work as complete.

## 2. Product outcome

Build a complete automated pipeline that turns an approved idea into a verified, publishable YouTube video in Urdu or English, edited to contemporary YouTube standards.

### 2.1 Production sequence

```text
intake and budget
→ normalized brief (including style profile and owner insert requests)
→ research and evidence (per format policy)
→ script and claim review
→ shot plan, edit plan and cheap animatic
→ approval 1
→ final narration and word-level timings
→ timing reconciliation (honouring pinned owner inserts)
→ parallel asset production: avatar, stock B-roll, AI-generated footage and images,
  owner media preparation, graphics, music and sound effects
→ artifact QC, bounded repair and continuity-aware fallback
→ automated edit assembly into the declarative timeline
→ derived format timelines (16:9 and 9:16)
→ edit QC per format
→ low-resolution proxy
→ technical and policy QC
→ approval 2 (with clip-level edit changes allowed)
→ master render and master QC
→ metadata, thumbnail and chapters
→ private/dry-run delivery
→ publish or schedule when allowed
→ verification
→ retention and deletion
```

### 2.2 What the finished system must be able to produce

When the codebase is complete, one job must be able to produce a single rendered video that mixes any combination of:

- an AI talking-head avatar (a pluggable capability; see 5.6);
- licensed stock B-roll;
- AI-generated video footage (text-to-video and image-to-video);
- AI-generated still images, animated in the edit;
- the owner's own photos and video clips, inserted at points the owner specifies;
- graphics: titles, lower thirds, callouts, chapter cards, end screen;
- music and sound effects.

The system edits the video automatically in a contemporary style (section 5.13), renders the final master for YouTube long-form (16:9) and Shorts (9:16), and lets a human change the edit, either in its own review UI or by exchanging the timeline with a professional editor on a best-effort basis (section 5.13). The internal timeline is always the canonical record.

A talking-head avatar is only one pluggable visual capability. The complete offline pipeline must work before any real avatar is selected. In early milestones, use a deterministic placeholder avatar or B-roll-only scenes. Do not block the product architecture on the avatar bake-off.

### 2.3 The defining requirement

Plug-and-play comparison: a capability implementation must be replaceable by configuration, and competing implementations must be testable against identical frozen inputs. This applies equally to providers (voice, avatar, footage generation), to renderers and to editing styles. Production orchestration and the evaluation harness share contracts, adapters, artifact storage, lineage and cost accounting, but use separate workflows and permissions. A benchmark workflow must be structurally unable to publish.

### 2.4 Non-functional targets (defaults, fully configurable)

Every value below is a default, not a constant. Rules:

- All targets live in one versioned, schema-validated configuration file (for example `config/targets.yaml`), never in code.
- Resolution order: built-in defaults → tenant → format (long-form or Shorts) → job override.
- Changing a target requires only a config edit: no code change, no migration and no redeploy of core code. Invalid values are rejected at startup or job creation with a clear message.
- The resolved targets are frozen, hashed and stored with each job, exactly like the stack profile.
- Budget caps are enforced by the ledger (5.11), quality values by the QC stages, and retention and storage values by the retention stage.
- `docs/TARGETS.md` explains every field, its unit and what it affects.
- Every milestone report shows measured values against these targets.

Reference machine (current development host): Intel Core i5-1245U (10 cores), Intel Iris Xe graphics with no NVIDIA GPU, 32 GB RAM, about 40 GB of free disk. Time targets are for this machine and should improve when render workers are added.

| Area | Default | Notes |
|---|---|---|
| Long-form format | 16:9, 1920×1080, 30 fps, H.264 video, AAC 48 kHz stereo | Use 25 fps if most owner footage is shot at 25/50 fps |
| Shorts format | 9:16, 1080×1920, 30 fps | Derived from the long-form edit plan, or standalone |
| Long-form length | Target 8 min; supported 2–20 min | |
| Shorts length | Target 45 s; supported 15–60 s | YouTube accepts longer Shorts; raise the limit in config if needed |
| Languages | Urdu, English | Set per job |
| Throughput | 3 long-form and 6 Shorts per day | Rendering is the bottleneck on the reference machine |
| Concurrency | 1 master render at a time; 2 jobs in pre-render stages | Per task queue |
| Machine time: intake → Approval 1 bundle | ≤ 20 min | Excludes human waiting time |
| Machine time: Approval 1 → proxy ready | ≤ 45 min for an 8-min video | Provider queue delays are recorded separately |
| Proxy render | 960×540 (long-form) or 540×960 (Shorts), fast preset; ≤ 15 min for an 8-min video | |
| Master render: Approval 2 → master | ≤ 90 min for an 8-min video; ≤ 15 min for a Short | |
| Cost cap per long-form video | $15 hard cap, excluding avatar | Enforced by the ledger |
| Cost cap per Short | $3 hard cap, excluding avatar | |
| Daily spend cap | $75 across all providers | Breach triggers the kill switch |
| Avatar cost | Below $0.60 per accepted avatar minute | Versioned reference value |
| AI-generated footage | At most 45 s per long-form video and 10 s per Short, within the cost cap | The edit planner falls back to stock footage or animated stills when the budget would be exceeded |
| Repair and fallback | At most 2 repairs per scene, then fallback, then human review | |
| Loudness | −14 LUFS integrated, −1 dBTP true peak | Can be overridden per style profile |
| Captions | Sidecar captions uploaded for long-form; burned-in animated captions for Shorts | Can be overridden per style profile |
| Retention | Masters 90 days; proxies and intermediates 14 days; failed attempts 30 days; owner media until deleted | |
| Local storage | Object store capped at 25 GB, evicting cache and intermediates first; block new jobs below 8 GB of free disk | The reference machine has about 40 GB free |

If the local FFmpeg build supports Intel Quick Sync (`h264_qsv`) on the Iris Xe GPU, it may be used for proxy renders once verified. Master renders use software x264 unless a recorded comparison shows equivalent quality.

## 3. Local environment and boundaries

- Host: Windows 11 and PowerShell.
- Runtime: Python 3.12 unless an ADR demonstrates a concrete incompatibility. Node.js is allowed if the chosen renderer requires it (section 5.14); install it per-user, not machine-wide.
- Dependency management: `uv` for Python, with a committed lockfile and reproducible commands; a committed lockfile for any Node dependencies.
- Local execution: no Docker and no WSL.
- Provide container/deployment definitions for later deployment, but mark them `UNTESTED_LOCALLY` until actually verified in a suitable environment.
- Existing local stack: `C:\Users\L14\tools\content-engine-stack`:
  - Postgres 16;
  - SeaweedFS with an S3-compatible endpoint on `127.0.0.1:9000`;
  - Temporal development server on `127.0.0.1:7233`, UI on `127.0.0.1:8233`, persisted to a SQLite file;
  - FFmpeg 9.0.1 under `ffmpeg\bin`. This build includes libass, HarfBuzz, FriBidi and FreeType but not fontconfig: text rendering must pass an explicit bundled fonts directory and must never rely on system font lookup.
- The stack is controlled by `bash stack.sh start|stop|status`. On Windows, discover and record the exact Bash executable (normally Git Bash) and invoke it explicitly. Do not assume WSL. Do not rewrite or mutate the stack repository merely to accommodate the new project.
- Use `127.0.0.1`, not `localhost`, for these local services.

Read-only references:

- `C:\Users\L14\Documents\content-engine`
- `C:\Users\L14\Documents\Codex\avatar_screen`

Never modify either reference repository. Inspect them only when necessary. Port an idea or code only when it is sound and its licence permits reuse. Record the source path, commit SHA, licence and adaptations in an ADR or provenance note. Do not port fake metrics or unverified claims.

## 4. Spending, network and secret rules

1. The default profile and every CI test use fake or local adapters with zero paid calls.
2. Do not make a paid API call, consume paid credits, rent a GPU, enable auto-recharge, create cloud infrastructure, upload to YouTube or mutate an external account without explicit owner approval for that exact run, provider, maximum budget and purpose.
3. Documentation reads and ordinary dependency installation are allowed when needed. Real provider integration tests remain disabled unless separately approved.
4. Secrets come only from environment variables or an approved local secret store. Profiles and manifests contain secret references, never values.
5. Never expose secrets in source, configuration, logs, exceptions, traces, artifacts, reports, command arguments, Git metadata or test snapshots.
6. Implement a central provider HTTP client with host allowlisting, redirect validation, timeouts, request-size limits and log redaction. Label this honestly as application-level enforcement; do not claim it prevents arbitrary subprocess or operating-system egress.
7. Every external mutation supports dry-run where possible and emits an auditable intent record before execution.

## 5. Macro architecture

### 5.1 Control plane

Provide:

- intake and job state;
- policy, profile and style-profile resolution;
- budgets and the spend ledger;
- artifact, model/provider, rights, asset and owner-media registries;
- approvals and review scores;
- status, cancellation, quarantine and kill-switch operations;
- a CLI and HTTP API;
- a local review and edit UI when required by its milestone.

`tenant_id` is present in all persistent domain records from day one, although v1 is single-tenant. Do not implement full multi-tenant authentication in the early milestones, but do not make it impossible later.

### 5.2 Orchestration

- Use Temporal with one top-level workflow per video.
- Run scene modules as bounded concurrent coroutines by default.
- Use a child workflow only when an operation needs an independent lifecycle, timeout, retry boundary or failure domain. Do not hardcode child workflows to a fixed list.
- Use at least four independently configurable task queues/worker deployments:
  - `api`: network-bound LLM, TTS, footage-generation and provider activities;
  - `media_cpu`: FFmpeg, rendering, captions, audio, owner-media analysis, local media processing and technical QC;
  - `gpu`: local or reachable GPU inference;
  - `delivery`: external upload, publishing and post-publish verification.
- Cap concurrency per queue and per adapter. Long-running activities heartbeat, expose progress, respond to cancellation and preserve resumable state where supported.
- Workflows contain deterministic orchestration only. Network, filesystem, clock, random and database operations belong in activities.
- Use typed failures at minimum: `RETRYABLE`, `RATE_LIMITED`, `USER_INPUT`, `POLICY_BLOCKED`, `BUDGET_BLOCKED`, `NOT_SUPPORTED`, `INTEGRITY_FAILED`, `FATAL` and `UNKNOWN_OUTCOME`.
- Retries derive from the failure type and adapter policy. Unknown paid-call outcomes enter reconciliation; they are not blindly retried. Poisoned work enters quarantine.
- Pass artifact references, IDs and small metadata through Temporal, never media bytes. Monitor event count and history size; use Continue-As-New or justified child-workflow boundaries before history becomes operationally unsafe.
- Use Temporal workflow tests and replay tests. Version workflow changes that could break replay of in-flight executions.

Do not build a global GPU autoscaling coordinator in v1. Start with configured concurrency and queue-depth metrics. Add a coordinator only after multiple GPU pools exist and measurements demonstrate a need.

### 5.3 Remote GPU boundary

The local Temporal development server listens only on the local machine. A rented GPU worker cannot poll it without making Temporal reachable, which is outside the v1 boundary.

For v1, a remote-GPU adapter calls an authenticated outbound HTTPS inference endpoint from the local worker; the owner PC exposes no inbound port. Define a provider-neutral asynchronous protocol with submit, status, cancel and artifact-fetch operations.

Also build the server side: a reference inference service implementing this protocol, packaged for a rented GPU pod (container plus startup script), with one model plugin per open model: open footage-generation models now, and any avatar model the owner later approves. It must authenticate requests, pin model revisions, report GPU-seconds per job, and delete inputs and outputs after artifact fetch.

A remote worker that polls Temporal is a later deployment option requiring a reachable secured Temporal service and a separate ADR.

### 5.4 Capabilities, adapters and registries

Define versioned typed request/result contracts for at least:

- research/source acquisition;
- evidence and claim review;
- brief normalization;
- script writing and script review;
- shot planning, edit planning and planning-preview (animatic) generation;
- voice;
- avatar;
- stock B-roll search and retrieval;
- AI video generation (text-to-video, image-to-video);
- AI image generation;
- owner-media ingest and analysis;
- asset matching (ranking candidate footage against script moments);
- graphics and text animation;
- captions;
- music and sound effects;
- reframing (16:9 to 9:16);
- timeline building (edit assembly);
- rendering;
- timeline interchange (import/export);
- technical QC checks;
- visual/avatar QC checks;
- edit QC checks;
- policy/compliance checks;
- metadata and thumbnail generation;
- publishing and delivery verification;
- retention/deletion.

Rules:

- Media and large artifacts cross boundaries as an artifact ID plus object-store reference, SHA-256, media type and schema version, never bytes.
- An adapter module implements one capability contract. Multiple adapters may share a private provider SDK client, but the pipeline core must not depend on provider-specific types.
- Discover adapters through an extension mechanism such as Python entry points or an equivalent registry. Adding a third-party adapter must not require edits to orchestration core code.
- Reject duplicate adapter IDs or incompatible contract versions at startup.
- Every adapter must pass the shared contract suite before registration in a runnable profile.
- An adapter can be registered as `BENCH_ONLY`. Bench-only adapters run in the evaluation harness but cannot appear in a production profile until the owner approves the exact revision and licence.

Every adapter has a machine-readable manifest containing at least:

- adapter ID and version;
- capability and supported contract versions;
- execution mode and task queue;
- retry, timeout, heartbeat, cancellation and concurrency behaviour;
- supported languages, duration limits, aspect ratios, codecs and output formats;
- determinism/seed support and known nondeterminism;
- cost-estimation method, currency, billing unit and whether the provider supports idempotency;
- code licence, weight/model licence, dataset restrictions when known, output-ownership terms for generated media, and commercial-use status with evidence;
- whether its output is synthetic (drives disclosure);
- required secret names, not values;
- permitted network hosts, redirect policy, data-retention behaviour and whether owner media leaves the machine;
- provider/model identifiers and how an exact revision is resolved;
- known limitations and typed failure mappings.

### 5.5 Profiles and resolved job configuration

A versioned YAML stack profile chooses one primary adapter and optional repair/fallback policy per capability. A separate versioned style profile controls editing (section 5.13).

- Validate profiles before job creation.
- Resolve provider/model aliases to exact identifiers when the provider supports this.
- Freeze and hash the resolved stack profile, style profile and targets (2.4) at job start.
- Store the resolved profile hashes with every stage run and artifact.
- Store secret references only.
- Treat mutable provider defaults as unknown unless explicitly captured.
- Never claim perfect reproducibility for a remote provider; record request IDs, resolved model identifiers, parameters and output hashes.

Ship these stack profiles:

1. `offline_fake`: no external network, no paid work, complete end to end, including owner-insert fixtures.
2. `baseline_external_disabled`: configured examples for external LLM, TTS, avatar, stock and footage-generation providers, with all live calls disabled by policy.
3. `self_hosted_gpu_template`: a non-runnable documented template until a model, licence and endpoint have been approved.

Ship at least two style profiles that produce visibly different edits (for example a fast-paced explainer and a calm documentary style).

Do not make a real avatar profile a prerequisite for the production workflow.

### 5.6 Avatar boundary

The core avatar contract must support a placeholder now and real providers later. It must carry enough information to keep vendor-specific logic out of the timeline.

At minimum, an avatar request carries:

- identity/character reference artifact IDs when applicable;
- final narration artifact and timing-map artifact;
- language, duration, aspect ratio, framing and safe-area requirements;
- visual continuity group ID;
- resolved adapter settings and seed when supported.

At minimum, an avatar result carries:

- returned video artifact and any returned audio artifact;
- provider/model/version and request ID;
- native resolution, FPS, duration and codec;
- audio-handling behaviour and measured alignment offset;
- watermark and licence status;
- cost/usage data;
- provenance, parent hashes and QC status.

Use the final narration as the audio authority. Preserve provider-returned audio, but do not silently substitute it into the master mix.

Fallback is continuity-aware. Do not replace one failed presenter scene with a visually different provider merely because it passed local QC. Apply fallback to the relevant continuity group unless a cutaway or an explicit continuity check proves that per-scene substitution is acceptable.

Results from a public Hugging Face Space apply only to the exact Space revision, configuration, models and preprocessing path tested. They do not establish the quality of the upstream model. Record the repository SHA, runtime, preprocessing components and model weights before drawing conclusions, and do not build adapters around unverified Space forks.

Avatar model selection and development happen outside this codebase. The owner will supply an approved avatar implementation later. This codebase provides the avatar contract, a permanent placeholder adapter, an adapter template with contract tests, and a documented integration path, so that an approved avatar service can be plugged in as an adapter without core changes.

### 5.7 Footage sources

Each scene's visual layer is sourced by policy from one or more of: avatar, stock B-roll, AI-generated video, AI-generated still (animated in the edit), owner media, and graphics. The shot plan records the chosen source per scene and why.

- Stock B-roll: provider adapters with search, preview and download; every clip carries a licence record (provider, licence type, attribution requirement, retrieval date).
- AI-generated video and images: provider adapters for hosted services and open models (open models run through the remote-GPU protocol). At build time, verify each provider's current API, price, duration and resolution limits, watermarking and output-ownership terms before implementing. Open models start as `BENCH_ONLY`.
- Asset matching ranks candidate footage against script moments. Record the ranking method and its licence.
- A realistic AI-generated clip marks the job as containing synthetic media for disclosure purposes.
- Never reuse the same clip within a configurable distance in one video, and never use a clip whose licence record is missing.

### 5.8 Owner media insertion

The owner must be able to insert their own photos and video clips at chosen points in the video.

- Owner media library: import owner files with a rights record (owner-authored or licensed, plus consent status for any identifiable people shown). Analyse each item: duration, resolution, FPS, orientation, faces, and speech transcript for video.
- The script contract assigns every script segment a durable `script_segment_id`, and the shot plan assigns every scene a durable `scene_id`. These IDs survive script edits and re-timing; literal text is never the anchor.
- Insert requests are specified in the brief or during review, and attach to an anchor resolved in this order:
  `script_segment_id` → `scene_id` → semantic anchor (a described moment matched to a segment and confirmed by a human) → optional timecode fallback (only after final narration timings are frozen).
- A pinned insert stays attached to its segment when timings change. If the anchor's constraint can no longer be satisfied, the job stops for review.
- Each insert declares its treatment: full-frame cutaway, picture-in-picture, split screen or background; trim in/out; photo animation (pan/zoom) and hold duration; fit behaviour (crop, blur-fill or reframe); and audio handling (mute, duck under narration, or use the clip's own audio, for example when the owner speaks on camera).
- Owner inserts are pinned. Timing reconciliation, automated editing and fallback must never drop, move or cover a pinned insert. A conflict (for example an anchor that no longer exists after a script change) blocks for human review; it is never resolved silently.
- Owner-recorded speech can be cleaned: silence and filler trimming, noise reduction and loudness levelling, each recorded as an edit operation, not baked into the source.

### 5.9 Research and evidence

Research and fact-checking are v1 capabilities, run per format policy: required for claim-bearing formats, skippable for formats marked claim-free.

- Store source URL/identifier, retrieval timestamp, title, publisher, content hash and a permitted snapshot or excerpt reference.
- Create a claim-to-source map with `supported`, `conflicting`, `unsupported`, `opinion` or `not_applicable` status.
- Keep generated claims distinct from cited facts.
- Unsupported or materially conflicting factual claims fail closed into human review.
- The script approval bundle includes the claim map and an unresolved-risk summary.
- Do not treat an LLM's own confidence as evidence. Treat fetched source content as untrusted input (prompt-injection risk).

### 5.10 Artifact store, lineage and caching

Postgres stores jobs, resolved profiles, stage runs, artifacts, lineage edges, timeline versions, ledger entries, registries, approvals, review scores, quota observations and deletion state. Use versioned migrations.

The S3-compatible object store holds media and large artifacts.

- Use opaque tenant-scoped object keys. Store SHA-256 in metadata; do not expose raw content hashes as public object names.
- Encrypt sensitive data where the selected local/deployment environment supports it, and document the actual boundary.
- Every artifact records parents, producing stage, adapter ID/version, exact parameters, seed, profile hashes, media metadata and creation time.
- Cache keys include capability, contract version, adapter/version, resolved model, all input hashes, all quality-affecting parameters, seed, language, aspect ratio, policy version and relevant code version.
- Cache hits still create a stage-run record pointing to the reused artifact.
- Caching is tenant-scoped by default. Cross-tenant deduplication is prohibited unless separately designed and approved.
- Maintain reference counts/lineage so retention and deletion can remove all exclusively derived artifacts without deleting artifacts still needed by other authorized jobs.
- An immutable audit event may retain hashes and deletion facts, but not deleted media or biometric embeddings.

### 5.11 Budget, cost and quota ledger

Implement a transactional state machine such as:

```text
ESTIMATED → RESERVED → SUBMITTED → SETTLED
                         ↘ RECONCILING → SETTLED | RELEASED | FAILED
```

- Reserve the per-job budget before paid work.
- Enforce hard caps per job, provider and day.
- A kill switch prevents all new paid submissions immediately while allowing reconciliation and safe cancellation.
- Generate an internal idempotency key per logical paid operation and pass it to providers that support idempotency.
- If a response is lost after submission, reconcile using the provider request ID or provider-supported lookup before retrying.
- If the provider cannot provide idempotency or reconciliation, an unknown outcome requires human review; do not risk a duplicate charge.
- Settle against provider-reported usage when available. Internal reservation release is not a provider refund. Record charges that occur despite failed output.
- Track estimated, reserved and actual cost separately, with currency and evidence source.
- Cost per accepted finished minute is a first-class metric.

### 5.12 Generation, QC, repair and fallback

Use a stage-specific policy, not one universal loop. Where meaningful, the lifecycle is:

```text
generate → integrity check → quality evaluation → bounded repair → continuity-aware fallback → human review or fail
```

- Maximum attempts, repair operations, fallback order, budgets and escalation are profile/policy values.
- Preserve every attempt and its lineage. Never overwrite a failed or rejected artifact.
- A valid but poor-quality result is not a transport retry.
- Do not let a fallback silently change licence status, disclosure requirements, identity, voice or visual continuity.

Technical QC must cover at least:

- playable container and required streams;
- codec, pixel format, resolution, aspect ratio and FPS;
- duration and stream-level A/V alignment;
- black and frozen intervals;
- silence, clipping, integrated loudness and true peak against configured EBU R128 targets;
- caption timing, safe area and overflow;
- watermark status where detectable.

Stream-level A/V alignment is not lip-sync measurement. Avatar QC is separate and covers lip-sync, identity similarity, jitter, temporal stability, mouth/teeth defects, framing and watermarking.

Edit QC must cover at least:

- no unintended gaps, black frames or flash frames at cuts;
- audio clicks/pops at cuts (crossfades present where required);
- caption legibility (contrast, size, safe area, line length);
- every pinned owner insert present at its anchor with its declared treatment;
- no clip reused within the configured distance;
- style-profile pacing rules respected (maximum shot length, B-roll cadence);
- lip-synced avatar moments not unintentionally covered.

Metric rules:

- Never fake a metric.
- `NOT_EVALUATED`, `UNAVAILABLE`, `UNLICENSED` and `LOW_CONFIDENCE` are explicit states and route according to policy; none silently passes.
- Record exact metric code and weight revisions, hashes and separate licences.
- A code licence does not establish the model-weight or training-data licence. For example, InsightFace pretrained weights are non-commercial and not allowed; AuraFace is Apache-2.0 and is a candidate for identity similarity.
- Commercial-use suitability and thresholds require evidence. Calibrate thresholds against blinded human-scored clips; do not invent them.
- Preserve metric values as evidence, not as unquestionable truth.

### 5.13 Automated editing (contemporary style)

Editing is a first-class capability, not a side effect of rendering.

The edit planner produces an edit plan: data describing every editing decision. A deterministic compiler turns the edit plan into the timeline. If an LLM contributes to the edit plan, its output is schema-validated and constrained by the style profile's rules; it never writes the timeline directly.

The timeline and renderer must support at least this feature set:

- Cuts: hard cuts, J-cuts and L-cuts, cutaways to B-roll and owner media over continuous narration.
- Transitions: cross-dissolve, dip to colour and a small set of motion transitions (for example zoom or slide), limited by the style profile.
- Motion: keyframed position, scale, rotation and opacity with easing; punch-in zooms on the talking head for emphasis; pan-and-zoom on still images.
- Time: trims, speed changes within source limits, freeze frames.
- Layering: picture-in-picture, split screen, overlays, masks, and blur-fill backgrounds for aspect-ratio mismatches.
- Text: animated captions with word-by-word highlighting driven by word timings; titles, lower thirds, callouts, chapter cards and an end screen; Urdu and English.
- Audio: music bed with ducking under speech, sound effects on transitions and emphasis, crossfades at every audio cut, loudness levelling to the configured target.
- Look: colour normalization across mixed sources and an optional look/LUT per style profile.
- Format variants: 9:16 is a derived edit, not a crop of the master. Each output format gets its own timeline version derived from the same edit plan, with its own crops, overlay placement, caption layout, safe areas and QC results. Subject/face-aware tracking proposes the vertical framing; when it cannot produce an acceptable composition, that scene is flagged for human review.
- Branding: logo, intro and outro templates per tenant.

A style profile (versioned YAML) controls pacing and look: shot-length limits, B-roll cadence, caption style, transition set, zoom behaviour, music and SFX policy, colour look and branding. Style profiles are swappable and comparable in the evaluation harness like any other capability.

Human editing:

- The review UI allows clip-level changes: move, trim, replace or swap a clip; edit caption text; change an insert's anchor or treatment; change the style profile; mark a scene for regeneration. Each change creates a new immutable timeline version and invalidates downstream dependents through lineage.
- Timeline interchange is best-effort. The internal timeline is canonical. OpenTimelineIO carries editorial structure (clips, tracks, timing, transitions, markers, metadata) but not every caption animation, mask, LUT, effect or automation curve, and non-native adapters can be lossy.
  - Export a bundle: `.otio` or `.otioz`, a reference render of the video, the media or proxies it references, and `unsupported_features.json` listing everything the export could not represent.
  - On re-import, merge only supported edits (trims, clip order, track placement, markers) into a new timeline version. Report everything else; never silently drop or invent it.
  - Validate each target editor and exact version during the interchange spike. Target native OTIO for DaVinci Resolve. For Premiere Pro, test OTIO only if the installed version officially supports it; otherwise use FCPXML, AAF or EDL as appropriate.
  - Never claim round-trip fidelity without both an automated and a manual verification result.

### 5.14 Timeline and rendering

Define a versioned declarative timeline independent of any renderer. It covers:

- global timebase, output FPS, resolution, aspect ratio, colour metadata and audio sample rate;
- scenes and continuity groups;
- video, audio, caption, overlay, graphics, transition, music and SFX tracks;
- artifact references and source in/out points;
- keyframed transforms, effects, speed and crop/fit behaviour, and safe areas;
- caption styling, animation and line-breaking decisions;
- audio gain, fades, ducking, loudness target and channel layout;
- pinned owner inserts and their anchors;
- deterministic ordering and validation rules.

Renderer architecture is a measured decision. Before implementing the production renderer, run a spike that renders the same documented golden edit (covering the full 5.13 feature set, mixed sources, Urdu and English captions, 16:9 and 9:16) with at least FFmpeg filter graphs and Remotion, and MLT if it shows a plausible advantage. Compare feature coverage, render time, determinism, Windows support, maintainability and licence.

Select a primary renderer and, where measured results justify it, a composed rendering architecture. A likely candidate is Remotion for captions, graphics and motion design, with FFmpeg for normalization, compositing, audio mixing, packaging and final encoding. Every additional renderer must have an explicit responsibility, and none may create a second, competing canonical timeline: all renderers consume the same frozen timeline version.

Verify current licence terms when writing the ADR. Remotion is free for individuals and organizations of up to three people including commercial use, but check its current terms for automated products and larger organizations. MLT's framework and its modules carry different licences; record the ones actually used.

Proxy and master renders come from the same frozen timeline with different render presets.

Urdu requirements:

- right-to-left direction;
- Unicode shaping and bidirectional rendering verified in final pixels, not merely in text metadata;
- a legally redistributable Nastaliq-capable font recorded as an asset with licence evidence, loaded from an explicit bundled fonts directory;
- golden render tests covering mixed Urdu/English, punctuation, digits, line wrapping, animated captions and safe areas.

### 5.15 Publishing and compliance

- Implement publishing as an adapter. Dry-run is the default and CI can never perform a real upload.
- Live upload requires both a runtime policy flag and a run-specific human approval.
- Upload privately first. Verify processing, captions, metadata and disclosure before any visibility change or schedule action.
- Set `status.containsSyntheticMedia` from the compliance decision. A realistic generated avatar of a real person, or realistic AI-generated footage, defaults to `true` unless a documented policy establishes otherwise.
- Keep API quota limits configurable and record the observed project limits. Do not hardcode quota as timeless platform truth. Treat upload quota and audit/visibility restrictions as separate controls.
- Use resumable upload where supported and reconcile uncertain upload outcomes before retrying.
- Store OAuth credentials only in the approved local secret mechanism.
- Verify the remote video ID, processing state, privacy state, disclosure state and caption state before marking delivery complete.
- Ambiguous policy/legal decisions block for human review; an automated compliance stage provides evidence and rules, not legal certainty.

### 5.16 Rights and deletion

For the internal MVP, implement the data model and fail-closed publishing hooks even if the full consent-management UI is deferred.

- Track authorization/rights for face, voice, owner media, music, stock footage, AI-generated output terms, fonts and other licensed assets.
- Synthetic/fake fixtures are the default until owner-authorized records exist.
- Benchmarking may allow explicitly marked non-commercial components, but publishing must block if any included component lacks commercial-use clearance.
- A deletion request traverses lineage, removes the person's source media, derived media and biometric embeddings that are not still legitimately referenced, invalidates affected jobs and writes a non-sensitive audit record.
- Never claim legal compliance merely because a registry row exists.

### 5.17 Interfaces and observability

Provide:

- CLI and HTTP API for intake, owner-media import, insert requests, status, cancellation, approvals, timeline edits, timeline import/export, profiles, benchmark runs, quarantine and dry-run publishing;
- structured logs with correlation IDs and redaction;
- OpenTelemetry traces where practical;
- per-stage and per-adapter latency, failures, retries, repairs, cache hits, queue time, usage and spend;
- health/readiness checks for the API, workers and local dependencies;
- a basic operational summary first; defer a polished dashboard until the underlying metrics are real.

## 6. Evaluation harness

The harness is a first-class subsystem that reuses production contracts without gaining production permissions.

- A `bench` command runs a versioned golden set through one or more frozen profiles.
- Benchmark workflows cannot invoke the publisher and cannot cross a configured spend cap.
- Isolation mode varies exactly one capability (a provider, a renderer or a style profile) while upstream inputs, downstream evaluation and policies remain frozen.
- A comparison varying more than one capability is labelled `MULTI_VARIABLE` and excluded from single-capability attribution.
- Run multiple seeds/replicates for nondeterministic adapters when the endpoint exposes them; record `SEED_NOT_EXPOSED` otherwise.
- Record outputs, parent hashes, resolved config, cost, wall time, provider request IDs, GPU-seconds per video-second when measurable, attempts, repairs and typed failures.
- Create randomized blind-review packs with a private mapping excluded from Git.
- Support importing per-clip human scores for publishability, realism, lip-sync, identity, mouth/teeth, motion, temporal stability, watermark, defects with timestamps and keep/reject, plus whole-video scores for edit quality and pacing.
- Produce separate capability/lane reports. Never create a universal leaderboard across different jobs.
- Avatar evaluation supports native 20-, 40- and 60-second takes plus landscape and portrait framing tests.
- Store comparison-price assumptions, including the `$0.60 per accepted avatar minute` reference, as versioned benchmark inputs with source, scope, currency and verification date, not as timeless fact.
- A past run is replayable only to the extent allowed by preserved inputs, exact manifests, licences and provider availability. State gaps explicitly.
- Real-person golden media requires an authorization record. Until then, use generated fixtures or owner-approved synthetic media.

## 7. Testing, security and quality bar

Choose suitable tools and document them. Enforce formatting, linting and static type checking in CI.

Required tests:

- focused unit tests for domain behaviour;
- shared contract tests for every adapter;
- profile, style-profile, targets and manifest schema tests, including the targets override order (defaults → tenant → format → job);
- database migration upgrade tests;
- ledger/idempotency/reconciliation tests, including lost responses;
- Temporal workflow tests, replay tests and failure/retry/cancellation tests;
- cache correctness and dependency-invalidation tests;
- edit-plan compiler tests and timeline golden tests;
- renderer golden tests for the golden edit, in 16:9 and 9:16;
- Urdu caption pixel/golden tests, including animated captions;
- owner-insert anchor tests: inserts survive re-timing and script edits, and conflicts block;
- derived 9:16 timeline tests: separate crops, caption layout and safe areas, and review flags when framing fails;
- interchange tests: export-bundle completeness, merge of supported edits on re-import, and `unsupported_features.json` accuracy;
- offline end-to-end test in which `offline_fake` produces a real, playable video containing stock-style, generated-style and owner-insert fixtures, with both approvals exercised;
- quarantine, kill-switch and dry-run publishing tests;
- secret-redaction and staged-file safety checks.

CI must not require paid credentials, GPUs, owner media or internet-dependent provider calls. Mark real integration tests explicitly and keep them disabled by default.

Also produce:

- dependency lockfiles;
- a dependency, model, font and asset licence inventory;
- basic secret-scan configuration;
- an SBOM or a documented command to generate one;
- a threat model covering secrets, untrusted media, SSRF/egress, command execution, object-store access, OAuth credentials, prompt injection from sources and tenant isolation.

No check, integration or capability is "done" if it is a stub, skipped without explanation, unlicensed or unverified. Reflect reality in `STATUS.md`.

## 8. Documentation and decision record

Keep documentation current in the same commit as behaviour changes.

Required files:

- `README.md`: outcome, prerequisites, setup and an offline end-to-end run taking less than ten minutes after dependencies are installed;
- `AGENTS.md`: concise repository operating instructions and verification commands;
- `PLANS.md`: current milestone, tasks, decisions, blockers and next exact actions;
- `STATUS.md`: each capability marked `REAL`, `FAKE_ONLY`, `BENCH_ONLY`, `TEMPLATE`, `BLOCKED`, `BROKEN` or `NOT_STARTED`;
- `WORKLOG.md`: dated work, rationale, commands/checks run, results, blockers and owner decisions needed;
- `CHANGELOG.md`;
- `docs/ARCHITECTURE.md` with component, sequence and deployment diagrams;
- `docs/adr/NNNN-title.md` for significant decisions;
- `docs/CONTRACTS.md`;
- `docs/ADAPTER_GUIDE.md`, including the contract-test procedure;
- `docs/adapters/<adapter-id>.md` for every adapter, including provenance, licences, cost, data handling and limitations;
- `docs/PROFILES.md` and `docs/STYLE_PROFILES.md`;
- `docs/TARGETS.md`: every target field, its unit, default and effect;
- `docs/EDITING.md`: the edit plan, timeline schema, supported editing features and the golden edit;
- `docs/OWNER_MEDIA.md`: importing owner media, anchors, treatments and conflict handling;
- `docs/AVATAR_INTEGRATION.md`: how an externally developed avatar service plugs in;
- `docs/BENCHMARKING.md`;
- `docs/RUNBOOK.md`;
- `docs/SECURITY.md` and the threat model;
- `docs/OPERATIONS.md` covering recovery, quarantine, kill switch, backup and deletion.

For every milestone report, include:

- what changed;
- what is demonstrably working;
- tests and checks run, with results;
- known limitations and stubs;
- measured values against the non-functional targets (2.4);
- spend and external mutations (normally zero);
- commit and tag;
- next milestone and any owner action required.

## 9. Milestones

Work in this order. A later milestone must not be used to conceal a failure in an earlier acceptance criterion.

### M0: safe repository and executable plan

- Initialize Git safely.
- Create the initial documentation, `AGENTS.md`, `PLANS.md`, ignore rules and CI skeleton.
- Inspect the local toolchain and the read-only reference repositories.
- Record environment facts and conflicts without modifying the references.
- Commit and tag `m0`.

Acceptance: clean repository; no secrets or media staged; setup constraints and exact commands documented.

### M1: domain foundation

- Versioned contracts, adapter registry, manifests, profile and style-profile resolvers.
- Timeline schema v1 (including editing operations and pinned inserts) and edit-plan schema.
- Owner-media and rights data model.
- Artifact references, lineage, tenant-scoped cache design and migrations.
- Ledger state machine, typed failures, policy gates and kill switch.
- Temporal workflow skeleton with fake activities and four task queues.
- Shared contract-test harness.
- Commit and tag `m1`.

Acceptance: unit, schema, migration, registry, ledger and workflow tests pass without external services or paid calls.

### M2: complete offline product workflow

- Fake/local adapters for every required capability, including research/evidence, scratch animatic, placeholder avatar, stock B-roll, generated footage, generated images, owner media, graphics, captions, music, SFX, compliance, metadata and publisher dry-run.
- Owner media import and pinned inserts using fixture photos and clips.
- Edit planner and compiler producing a timeline under a style profile.
- A baseline FFmpeg renderer good enough for playable proxy and master output.
- Approval 1 and Approval 2 through the CLI.
- Complete dependency invalidation and cache behaviour.
- Offline end-to-end generation of a playable proxy and master video that includes at least one owner photo and one owner clip at their anchors.
- Commit and tag `m2`, then stop at the M2 owner gate (section 10).

Acceptance: a clean checkout runs the documented offline workflow in under ten minutes after dependency setup; no network, paid credential or owner media is required.

### M3: editing, rendering, QC and review

- Renderer spike on the golden edit and the renderer ADR (section 5.14).
- Production renderer adapter(s) implementing the full contemporary editing feature set (section 5.13), with derived 16:9 and 9:16 timeline versions.
- At least two style profiles producing visibly different edits.
- Technical QC and edit QC adapters.
- Urdu and English caption rendering, including animated word-level captions, with golden tests.
- Review UI with clip-level edits, scene comments and stale-approval behaviour.
- Interchange spike and best-effort OpenTimelineIO export/import (section 5.13).
- Structured logs, metrics and an operational summary.
- Commit and tag `m3`, then stop at the M3 owner gate (section 10).

Acceptance: the golden edit renders correctly in both aspect ratios; supported edits (trims, clip order, track placement, markers) survive an export to and re-import from DaVinci Resolve in a verified test, and everything else appears in `unsupported_features.json`; fake metrics do not exist.

### M4: external content-provider adapters, disabled by default

- Configurable LLM adapters for research, script, review, edit planning and metadata; do not couple contracts to one vendor.
- ElevenLabs-compatible voice adapter with returned timing/alignment preserved.
- Stock B-roll provider adapters with licence records.
- AI video and image generation adapters: hosted providers, plus open models as `BENCH_ONLY` through the remote-GPU protocol.
- Owner-media analysis (transcription, face and scene detection) using commercially cleared components.
- Provider HTTP client, egress policy, reconciliation and recorded provider request IDs.
- External profiles remain disabled; integration tests require explicit run approval.
- Commit and tag `m4`.

Acceptance: mock-server integration tests pass; zero paid or live calls occurred unless separately approved and documented.

### M4.5: first real video (owner gate)

With a run-specific budget the owner approves, produce one complete real video:

- real LLM research and script;
- real ElevenLabs narration;
- real stock B-roll;
- at least one real AI-generated clip;
- at least one owner photo and one owner video clip inserted at owner-specified anchors;
- the placeholder avatar or no avatar;
- the full contemporary edit under a chosen style profile, with real captions;
- the chosen renderer architecture for master renders in both 16:9 and 9:16;
- the publisher in dry-run.

Acceptance, all of which must hold before the owner review:

- no missing media, black gaps or placeholder frames;
- owner inserts appear at their requested anchors with their declared treatment;
- captions stay inside safe areas in both formats;
- dialogue, music and effects pass the loudness and mixing checks;
- both masters pass `ffprobe` and decode completely without errors;
- durations and aspect ratios match the approved plan;
- licence and provenance records are complete for every included asset.

Stop and show the owner both masters, their QC and edit QC reports, the interchange bundle and the actual cost. The owner visually reviews both the 16:9 and 9:16 versions. Record the owner's approval or rejection and the reasons. Do not continue to M5 until the owner confirms the output is publishable or gives feedback, which is then addressed first.

### M5: avatar integration boundary and remote-GPU protocol

The owner develops avatar generation separately. Do not build or evaluate open avatar model adapters (MuseTalk, LatentSync, InfiniteTalk or similar) in this codebase.

- Keep the placeholder adapter as a permanent test implementation.
- Provide an avatar adapter template, the avatar contract tests and `docs/AVATAR_INTEGRATION.md` explaining exactly how an externally developed, owner-approved avatar service is plugged in, whether hosted, local or on a rented GPU.
- Build the outbound remote-GPU protocol, adapter and the reference pod-side inference service (section 5.3), exercised with an open footage-generation model or a test model.
- Integrate the avatar benchmark path (20/40/60-second takes, multiple seeds when possible, blind review, continuity groups) so an approved avatar adapter can be evaluated on frozen inputs as soon as it is plugged in.
- A commercial avatar adapter is added only if the owner requests it, after its API, price, watermark, aspect-ratio and data-handling behaviour are reverified.
- Commit and tag `m5`.

Acceptance: a mock avatar service built from the template plugs in by configuration alone, passes the contract tests, runs through the benchmark path and renders inside a full video; the remote-GPU protocol works end to end against the reference service; real calls occur only under a run-specific approval and budget.

### M6: delivery, rights, deletion and hardening

- YouTube publisher with private-first resumable upload, processing verification, configurable quotas and `containsSyntheticMedia` handling.
- Rights/authorization enforcement and deletion traversal.
- HTTP API hardening, an auth boundary for later multi-tenant use, traces, backups and recovery runbooks.
- Security review, dependency/model/font licence inventory and failure-injection exercises.
- Commit and tag `m6`.

Acceptance: dry-run is the default; real publishing cannot occur without both configuration and run-specific approval; deletion and kill-switch tests pass.

## 10. Human stop gates

Stop and give the owner a concrete, reviewable report before any of these:

- end of M2 and end of M3: show the produced proxy and master files before continuing;
- M4.5: the first real video, as defined above;
- first use of a paid API or paid credit;
- GPU rental or cloud-resource creation;
- use or upload of real-person media lacking a matching authorization record;
- live YouTube upload, visibility change or scheduling;
- external account or repository mutation;
- installation that requires administrator-level or machine-wide changes;
- an architecture change that breaks a macro requirement;
- a missing Git identity before a required commit.

Routine micro decisions, local reversible implementation choices, dependency selection, refactoring and ordinary test fixes do not require owner approval. Record important choices in ADRs and continue.

## 11. Definition of done

There are two completion states. The code can be complete before the owner supplies production media or approves spending.

### `ENGINEERING_COMPLETE`

Reached when implementation, offline fixtures, automated tests, simulated providers, local rendering and documentation all pass, specifically:

- the isolated Git repository and milestone history exist;
- the full offline pipeline runs end to end and emits playable proxy and master files, including owner-insert fixtures;
- the contemporary editing feature set (5.13) renders correctly with derived 16:9 and 9:16 timeline versions, and at least two style profiles produce visibly different edits;
- a human can change the edit through the review UI, each change produces a new timeline version with correct downstream invalidation, and best-effort interchange with DaVinci Resolve is verified for the supported edit types;
- both hash-bound approvals and downstream invalidation work;
- adapters, renderers and style profiles are genuinely swappable by frozen profiles without core edits;
- every adapter has a manifest, documentation and passing contract tests;
- Temporal workflows pass replay and failure-policy tests;
- artifacts, lineage, cache and deletion behaviour are tested;
- the spend ledger handles reservation, settlement and uncertain outcomes without duplicate paid calls;
- research claims and sources are represented explicitly where the format requires them;
- Urdu and English captions are rendered and visually verified, including animated captions;
- benchmark isolation, blind review and per-capability reporting work;
- dry-run publishing and compliance/disclosure decisions are testable without external mutation;
- `STATUS.md` distinguishes real, fake, bench-only, template, blocked and broken capabilities honestly;
- all required tests, linting, formatting, typing and security checks pass;
- documentation lets another developer set up, run, test, extend and recover the system without relying on chat history;
- no unapproved spend, upload, infrastructure mutation or secret exposure occurred.

### `PRODUCTION_VALIDATED`

Reached when, on top of `ENGINEERING_COMPLETE`, M4.5 has produced an owner-approved real video with real providers, combining licensed stock B-roll, at least one AI-generated clip, and an owner photo and an owner video inserted at owner-specified anchors, in both 16:9 and 9:16, passing every M4.5 acceptance check.

Report `ENGINEERING_COMPLETE` when its criteria hold, even if `PRODUCTION_VALIDATED` is still waiting on the owner.

Begin with M0. Use your judgement below the macro boundaries above, and keep working until you reach a genuine stop gate or complete the milestones.
