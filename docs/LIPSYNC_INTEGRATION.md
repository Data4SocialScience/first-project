# Supplied-media lip-sync avatar integration — 2026-10-15

`lipsync_avatar` is registered through the existing `vp.adapters` entry-point
group. `vp avatar-scene` invokes the normal `StageRunner`, `AvatarRequest` /
`AvatarResult`, pipeline ledger, lineage and artifact store. It deliberately
does not invoke script, narration, other providers, fallback or publishing.

The thin adapter calls the existing avatar repository's Python environment via
`lipsync.pipeline_bridge`; that package retains all preparation, frozen model /
image settings, one-submit intent, provider Job ID, service readback, ACK,
projection, watchdog, cancellation and assembly behavior. No image rebuild or
GPU dependency change. OCI digest remains UNKNOWN.

One continuous 16:9 real-footage scene,1–1125frames, is supported. Photo-avatar
remains in the product plan and the existing adapters remain registered; this
adapter is not a photo-animation implementation. Automatic whole-story/multi-scene
batching is not added. Existing general pipeline profiles/defaults are unchanged.
For supplied material, use this capability-specific entrypoint rather than
regenerating upstream script/voice stages.

## This authorized run

Owner's direct task prompt authorizes exactly one new A100 Job with a separate
$1.80 planning allowance. Renewed authorization links the original A processing
attestation to the cadence-aware content identity. It is **not** a signed subject
release. Long originals and the44.1kHz stereo delivery WAV stay local; only derived
inference segments, worker/plan and verified ACKs go to private HF storage.

The existing pipeline run approval is outside `artifacts/`, bound to provider,
run ID and content identity. The pipeline ledger retains its reservation in
RECONCILING while actual provider charge is UNKNOWN; estimates are not settled
as actual charges. Private HF execution requires `allow_listed` and explicit
owner-media egress permission. The package's strict CLI command/destination
allowlist governs subprocess operations: the pipeline HTTP guard cannot observe
or enforce arbitrary subprocess/OS traffic. No claim of OS-level network isolation.

The A100 read-only check returned$2.50/hour. The existing35minute provider timeout
plus4minute planning reserve gives$1.625, under$1.80. Queue600s, whole2280s,
cancel reserve90s and per-segment20%projection remain. These controls do not
guarantee an exact dollar charge. Historical charges remain separate/UNKNOWN.

## Invocation and same-Job recovery

From `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline`:

```powershell
$env:VP_NETWORK_POLICY = 'allow_listed'
$env:VP_ALLOW_OWNER_MEDIA_EGRESS = '1'
uv run --offline vp avatar-scene --spec C:/Users/L14/Documents/Codex/avatar_screen/production_canary/artifacts/pipeline-canary-A-20261015/pipeline_spec.json --workdir artifacts/pipeline-canary-A-20261015

# Recovery only; never a new submission or a different record root:
uv run --offline vp avatar-scene --spec C:/Users/L14/Documents/Codex/avatar_screen/production_canary/artifacts/pipeline-canary-A-20261015/pipeline_spec.json --workdir artifacts/pipeline-canary-A-20261015 --action resume
```

`--action cancel` addresses only the same recorded identity. A lost response
cannot buy a replacement Job. The package's independent watchdog remains the
paid-runtime safety net if the pipeline process is interrupted. A same-host
watchdog cannot survive host shutdown; provider timeout still applies.

Artifacts/results are in `artifacts/pipeline-canary-A-20261015/`: private SQLite
stage/ledger metadata, owner-input and output object-store artifacts,
`avatar_request.json` and `pipeline_result.json`. Package raw segments, timing,
guards and service evidence remain under the shared durable identity root in
`avatar_screen/production_canary/artifacts/lipsync-jobs/`.

## Truthful alignment/result contract

`AvatarResult.video` is the generated pipeline artifact; `provider_request_id`
is the HF Job ID. `returned_audio` retains the original narration authority.
The MP4 embeds AAC encoded at the original44.1kHz stereo layout, not the16kHz
model audio, and this is not a lossless PCM remux.

`audio_alignment_offset_s` is nullable: this adapter sets it to null because
mouth-to-speech synchronization was **not measured**. The separately named
container stream-start offset measures only timestamps. Equal duration/start
time, frame counts and mechanical validation do not prove correct lip sync.
No word timings, identity/lip-sync scores or quality judgment are generated.

## Offline evidence

31 focused pipeline tests passed: native package fake-backend dispatch, cache,
explicit same-Job resume, default-deny HF rejection, preserved photo/placeholder
routes, and existing avatar/contracts/registry/profile tests. Ruff and mypy pass
for the new implementation modules. One development test invocation passed all
cases but its JUnit writer was correctly blocked by the repository artifact
isolation guard; the successful rerun wrote JUnit to a unique OS temp path.
The guard was not loosened. Live result is recorded separately after completion.

## Actual single-Job outcome

**Real delivery failed; integration is not end-to-end proven.** Job
`6ad058a4c66288145224b7d1` reached RUNNING, then the host startup-ACK sequence
hit `TimeoutError: LOCAL_CLI_TIMEOUT_REMOTE_STATE_UNKNOWN`. Same-Job recovery
hit that timeout again. The independent watchdog confirmed **CANCELED** with
`STALE_SUPERVISOR_HEARTBEAT` during the local client repair. No segment/output
video was returned; no placeholder or B-roll was substituted. Exactly one HF
submission occurred; no replacement Job.

The host-side staged-handshake repair passes42package/connector tests offline,
but was not validated by another paid Job. Runtime startup verified CUDA, input
hashes and the frozen manifest on an A100-SXM4-80GB. Inference/quality remain
NOT_EVALUATED or UNKNOWN as applicable. OCI digest and actual charge UNKNOWN.
Elapsed-time billing proxy ~$0.21 is not provider-reported consumption.

Full report: `C:/Users/L14/Documents/Codex/avatar_screen/production_canary/runs/pipeline-canary-A-20261015/REPORT.md`.
The normal `pipeline_result.json` contains the failure; there is no generated
video artifact reference. The documented recovery command only reports this
canceled Job now—it does not restart it. No B/C or publication was performed.

## Explicit replacement — 2026-10-17

The owner separately authorized one replacement, not a resubmission of the old
identity. Content identity stays unchanged; `execution_attempt_id` binds the new
approval, ledger idempotency key, bridge result and artifact lineage. The package
isolates controls/remote paths/ACKs by that durable attempt and confirms the
predecessor terminal before submission. Repeating this request or `--action
resume` can only recover its existing Job. No automatic replacement is allowed.

Repaired host control flow and exact invocation/recovery commands:
`C:/Users/L14/Documents/Codex/avatar_screen/docs/lipsync/REPLACEMENT_CONTROL.md`.
New spec/workdir: `pipeline-canary-A-replacement-20261017`, separate from the
historical failed pipeline dispatch. No worker/image/dependency changes; no
production-readiness or lip-alignment claim. Actual charges remain UNKNOWN
unless provider evidence establishes them.
