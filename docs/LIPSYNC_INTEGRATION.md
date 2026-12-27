# Supplied-media lip-sync adapter

The `lipsync_avatar` adapter connects this pipeline to the separate avatar
repository through its `lipsync.pipeline_bridge` command. The pipeline owns the
`AvatarRequest`/`AvatarResult` contract, stage run, ledger reservation and final
artifact lineage. The avatar repository owns its model setup, inference,
provider job recovery and output validation. The two repositories remain
independently installable.

For current setup, full-pipeline commands and recovery steps, use the
[operator guide](LIPSYNC_OPERATOR_GUIDE.md).

The `vp avatar-scene` command runs a single supplied 16:9 or 9:16 scene. It imports the
source video and narration into the pipeline artifact store, checks their hashes,
then dispatches the avatar stage. It does not generate a script or narration,
run the full editorial pipeline, or publish a video. Automatic long-narration
batching is available through the normal pipeline described below. Photo
animation remains an upstream preparation step.

## Safety and result semantics

- The default backend is offline. A paid Hugging Face run requires explicit
  run approval, the allow-listed network policy, owner-media egress permission,
  and a pipeline ledger reservation.
- Interrupted or ambiguous provider operations retain an unknown outcome and
  must be recovered against the same recorded identity and attempt. They must
  not silently submit a replacement job.
- The adapter imports output bytes only after checking the bridge identity and
  output hash. The video artifact retains source, narration and timing inputs as
  parents; the bridge record is retained as evidence.
- Before importing a successful result, it also requires the package's full
  decode/audio validation and verifies the native 1920×1080 landscape or
  1080×1920 portrait H.264/yuv420p canvas on the exact 25 fps timestamp grid,
  plus one audio stream.
- `audio_alignment_offset_s` is `null` when mouth-to-speech alignment was not
  measured. Container stream start offset is reported separately and must not be
  presented as lip-sync quality.
- The manifest marks owner-media egress and licensing limitations. A successful
  adapter call does not establish commercial clearance or visual quality.

## External dependency

The avatar repository and its Python environment must be available on the host.
The scene specification points to that repository, its interpreter, a prepared
request, backend configuration, durable store and bridge record. Those paths
and provider settings are machine-specific configuration; they are not vendored
or inferred by this repository. The offline integration test mocks the bridge
process and does not make provider calls.

## Reviewer runbook

Use a private working directory and the owner-approved scene specification.
Keep the specification, source clip, narration WAV, backend configuration,
bridge record and generated media outside Git. Do not put tokens in the
specification or approval file; provider credentials belong in the environment
used by the avatar package.

First run the offline checks from the pipeline checkout:

```sh
uv run pytest -q tests/test_lipsync_avatar.py tests/test_cli.py
```

The automated tests stub the bridge subprocess. A separate smoke check can use
the avatar package's explicit `fake` backend to exercise the real local bridge
without a GPU job. A fake result only proves the bridge and artifact handoff;
it does not assess visual lip-sync quality.

For a real scene, ensure the pipeline environment can discover the registered
adapter and that the private spec points to the avatar package, its Python
environment, request, backend configuration, store and bridge record. Then run:

```sh
uv run vp avatar-scene --spec "$LIPSYNC_SPEC" --workdir "$LIPSYNC_WORKDIR"
```

On a native Linux host, set the private backend's `hf_executable` to the
absolute path returned by `command -v hf`; the current package already accepts an
explicit executable path. The separate `fix/linux-hf-cli-resolution` branch in
`talking-avatar-engine` also lets the config use the bare name `hf`. Set
`package_python` to the avatar checkout's Linux Python interpreter and use the
absolute paths returned by `command -v ffmpeg` and `command -v ffprobe`. Keep
these machine-specific paths in ignored private configuration, not in this repo.

Before a paid `hf-jobs` run, the owner must verify private runtime and storage
access, available Hugging Face credits, approved media and the intended
one-scene request. The pipeline also requires
`VP_NETWORK_POLICY=allow_listed`, `VP_ALLOW_OWNER_MEDIA_EGRESS=1`, and a run
approval at `$VP_RUN_APPROVALS_DIR/<job_id>.json` (or
`run_approvals/<job_id>.json`). The approval must bind the exact private package
identity and execution attempt, allow one paid job, and set the approved USD
ceiling to 180 cents. Do not create or reuse this approval until the owner has
explicitly authorized the spend.

If the command returns `UNKNOWN` or is interrupted after submission, preserve
the work directory and use the same spec and workdir to recover the recorded
attempt:

```sh
uv run vp avatar-scene --spec "$LIPSYNC_SPEC" --workdir "$LIPSYNC_WORKDIR" --action resume
```

Do not start a new render to replace an unknown attempt. `cancel` targets the
same recorded attempt and does not guarantee that a provider charge is avoided.
For a completed result, inspect `pipeline_result.json` and the delivered video;
the adapter's technical checks establish file integrity and format, not
perceptual lip-sync quality. A human visual review is still required.
Record the run using [the private A100 test record template](LIPSYNC_TEST_RECORD_TEMPLATE.md);
keep the completed record and linked evidence in the access-controlled run area.

## Normal pipeline: explicit whole-narration scene

The normal pipeline can now bind a supplied presenter to `lipsync_avatar` when
that adapter is selected by the stack profile. Pass the existing scene spec's
`lipsync` object as `brief["lipsync"]` to `OfflinePipeline.run`, alongside
`brief["supplied_narration"]`. **Also set `brief["presenter"]` to `footage` or
`photo`.** Without it the shot plan holds no presenter scene, and a full-frame
video is finished without the person. The object requires `package_root`,
`package_python`, `request_path`, `backend_config`, `store_root`, `bridge_record`
and `identity`; optional bridge operations retain their existing meaning.

The package request must contain exactly one presenter scene whose delivery WAV
has the same SHA256 as the pipeline's canonical narration. Local intake checks
the source and audio file hashes, imports the presenter into the artifact store,
and supplies its identity reference and bridge parameters to the normal avatar
stage. Missing configuration, changed media or mismatched narration fails before
presenter import. Existing adapter checks still enforce canvas, private provider
approval, budget, package identity and output evidence. This does not authorize
remote execution or change the adapter's current fixed $1.80 paid approval policy.

This explicit-request path uses a prepared whole-narration scene of at most
45 seconds. Automatic options support longer narration through the batch path
described below. Paid execution enforces presenter visual-review records. Keep
private source/request/backend files unchanged until execution; intake and the
adapter recheck hashes. Configuration survives the normal approval-1 checkpoint
and resume. Default non-lip-sync avatar bindings retain their existing behavior.

Unit tests cover supplied narration and input binding. The optional cross-repo
test below additionally runs the real local bridge and final renders under the
normal approval gates, using only the simulator.

## Cross-repository offline end-to-end proof

An optional test runs the real avatar bridge subprocess with its explicit local
`fake` backend, then completes the normal pipeline through both approval gates,
proxy/master/portrait rendering and QC. It does not mock the bridge or contact
Hugging Face. Its synthetic test card and tone do not assess facial quality or
speech pronunciation. It also verifies one simulator submission, presenter use
in the timeline and a single canonical narration track, without replaying the
avatar's returned audio.

Set the external checkout and interpreter explicitly; no package installation or
GPU access is performed by this test. For example, on Linux:

```sh
VP_TEST_AVATAR_ROOT=/absolute/path/to/talking-avatar-engine \
VP_TEST_AVATAR_PYTHON=/absolute/path/to/talking-avatar-engine/.venv/bin/python \
uv run pytest -q tests/test_lipsync_pipeline_e2e.py
```

Without those two settings the test reports a skip, not a cross-repo success.
On Windows set the same environment variables to the checkout and its
`Scripts/python.exe` interpreter before running the pytest command.
This test intentionally uses fixture rights under `offline_fake`; review and
separate fixture/default rights from real media clearance before a real
production workflow is declared complete.

## Real-media policy clearance

Real `lipsync_avatar` output artifacts now carry their source SHA256 and an
explicit simulator flag. Missing simulator evidence is treated as real. At
policy QC, real outputs cannot inherit default placeholder/fixture rights.
They require two non-fixture rights records in the same tenant:

- `kind=face`, `subject=presenter:<source SHA256>`, consent `granted`.
- `kind=ai_output`, `subject=ByteDance/LatentSync-1.6`, consent `granted` or
  `not_applicable`.

Both require explicit commercial clearance and an evidence reference. Expired,
ambiguous or missing records fail closed. These are recorded clearance decisions,
not automatic legal determinations. No real clearances are created by tests or
by input preparation. Explicit local simulator outputs retain the offline
fixture policy path. This policy gate does not replace processing/spending
approval or presenter visual review.

## Automatic local preparation

With the avatar package revision providing `create-request`, `brief.lipsync`
can omit `request_path`, `identity` and `bridge_record`. Instead supply:

```json
{
  "package_root": "/private/talking-avatar-engine",
  "package_python": "/private/talking-avatar-engine/.venv/bin/python",
  "backend_config": "/private/backend.json",
  "store_root": "/private/shared-engine-records",
  "work_dir": "/private/pipeline-scenes",
  "source": "/private/approved-presenter.mp4",
  "source_sha256": "REPLACE_WITH_SOURCE_SHA256",
  "source_start_s": "0",
  "limits": {
    "hourly_usd": 2.5,
    "allowance_usd": 1.8,
    "provider_minutes": 35,
    "whole_seconds": 2280,
    "queue_seconds": 600,
    "cancel_reserve_seconds": 90
  }
}
```

Paths are examples, not defaults. Limits do not authorize spending; the current
paid adapter still requires its separate exact $1.80 approval and private
engine authority. Use the explicit `fake` backend for offline proof. Use a
consistent shared store to preserve same-job recovery.

The pipeline snapshots its canonical narration bytes under `work_dir/<job_id>`,
invokes the package's local request builder, and verifies its returned request
hash and identity. Presenter/audio matching then uses the existing adapter
intake and verified bridge path. `.intake.json` retains preparation evidence.
Existing files are reused only when unchanged. Install/use the matching updated
avatar package in the selected interpreter; `package_root` alone does not
upgrade an installed wheel. Source-checkout tests explicitly supply the package
source through PYTHONPATH.

This mode automatically prepares one whole-narration scene up to 45 seconds;
it does not guess sentence cuts or create a multi-scene edit. The package's
local sample-index slicing command is available for explicit caller-selected
intervals, including slices of a longer master. Automatic shot-plan-to-sample
mapping and per-scene timeline orchestration remain separate work. Any paid run
still needs fresh approvals bound to the generated identity before execution;
local preparation never creates them.

## Enforced presenter review for the paid product path

Adapter v1.2.0 requires `brief.lipsync.presenter_review` (or the same field in a
single-scene spec) for `hf-jobs` execution through Content Engine:

```json
{"presenter_review": {"path": "/private/decision.json", "sha256": "REPLACE_WITH_DECISION_SHA256"}}
```

Use the avatar package's existing `review-input` and human `decide-input`
commands. The pipeline verifies the decision hash, referenced report hash,
accepted decision, successful technical report, exact presenter content hash,
warning acknowledgement and interval coverage. The reviewed interval must cover
the actual ceil(audio-samples × 25 / sample-rate) video frames, including any
sub-frame delivery rounding. A longer accepted interval can cover a shorter
rendered interval. No acceptance is generated automatically.

This gate runs before paid approval consumption, ledger reservation and bridge
submission. It is separate from processing/spending authority and commercial
clearance. Human reviewer identity is self-reported, not authenticated. Explicit
local simulator runs remain exempt; they cannot be reported as real HF outputs.
This is enforced at the Content Engine adapter boundary, not a new restriction
on independent standalone avatar-engine callers. Keep those independent routes'
existing authorization requirements.

Automatic preparation derives a stage-specific approval identifier:
`<job_id>__avatar__<execution_attempt_id>`. The corresponding owner-written file
lives in `VP_RUN_APPROVALS_DIR` (or `run_approvals`) under that identifier with
`.json` appended. It requires the same HF provider, USD 180-cent allowance,
package identity, attempt and single-job restrictions as before, plus the
standard purpose/approved-by fields. This approval is separate from the general
research/TTS run approval. An explicit `approval_id` can select a safe basename;
legacy single-scene specifications without it retain their existing job-ID key.
No approval is generated by automatic preparation.

Backend bytes are fingerprinted into stage inputs, then checked again by the
adapter. Switching a backend from fake to real cannot reuse a cached simulator
result. UNKNOWN_OUTCOME never triggers a pipeline fallback: preserve the store,
identity and attempt and resume that work. The offline cross-repo recovery case
simulates losing a completed bridge reply, resumes the pipeline, verifies one
simulator submission, and completes both final outputs. This proves control flow,
not provider billing or a fresh real GPU execution.

## Repeated presenter appearances

For the current automatic path, one canonical narration master (at most 45 seconds)
is lip-synced once. Every planned presenter appearance reads its corresponding
narration-clock interval from that master, including after edit transitions.
The compiler rejects intervals outside the master; edit QC checks source clock,
speed and bounds. Portrait reframing uses blur fill for these presenter clips
to preserve the full foreground frame. Longer automatic narration needs a
separate multi-request orchestration extension.

## Production CLI configuration

`vp run` accepts a private YAML stack-profile path as well as a built-in profile
name. The profile must retain `production: true`; explicitly bind its avatar
capability to `lipsync_avatar` and remove avatar from `not_used`. Supply
`supplied_narration` and `lipsync` mappings in the brief. The CLI validates these
mapping types before creating work, forwards both mappings, and freezes the
profile content in the checkpoint. Resume uses that frozen profile even if
the original private YAML is unavailable. Credentials and owner approval files
remain external; selecting a profile grants no spending or publishing authority.

## Automatic long-narration orchestration

Automatic local options (no manual `request_path`) now route narration longer
than 45 seconds through a batch of existing single-scene adapter executions.
The input source must cover the whole interval; no video looping is performed.
The existing package `create-request` command and single-scene request contract
remain the authority for preparation. No new Avatar engine deployment is needed.

With word timings, the batch selects a word-ending pause within each 45-second
window that can be rounded to a 25fps frame without crossing the next word.
Without timings, it looks for PCM16 pauses at or below -38 dBFS lasting at least
200 ms, then chooses frame-aligned cuts near balanced segment lengths. This is a
silence heuristic, not speech recognition or proof that a cut is linguistically
safe. If no usable pause exists, preparation stops. A caller can instead provide
reviewed `split_samples`; for the battery WAV at 44100Hz, `[1171296]` selects
26.56s. All internal cuts lie on video-frame sample boundaries, avoiding
cumulative frame rounding when outputs are joined.

Use the existing automatic options with `source`, `source_sha256`, `work_dir`,
package paths, backend path, store path and limits. Optional `segments` overrides
are keyed `S1`, `S2`, etc., for segment-specific `backend_config`, `approval_id`,
`presenter_review` and limits. Preparation stores each request/bridge under
`<work_dir>/S<n>/<job_id>/`; each gets its own content identity and approval.
The resulting child requests participate in the parent stage's cache identity.

Before starting a paid batch, all parts must have accepted source reviews and
matching owner approval records. The existing paid single-scene policy remains
USD 180 cents per part; batch configuration requires `max_total_budget_minor`
covering the sum of those allowances. This is distinct from the earlier direct
engine battery experiment's two $1 limits: that experiment does not change the
product adapter's spending policy. The pipeline ledger still enforces the job's
budget, and preparation never creates paid approvals. Use the fake backend for
zero-cost offline validation.

Execution retains the original package store/identity and bridge record for each
part. On interruption, resume the pipeline: package recovery reuses completed
jobs rather than replacing them. UNKNOWN_OUTCOME still stops provider fallback.
Verified videos are joined in order as a silent presenter master; the normal
Content Engine timeline adds the original narration once, preserving its audio.
This is lip-sync orchestration; automatic looping, fresh photo animation and
publishing are separate capabilities.

Focused offline test (requires local Avatar checkout/environment):

```sh
VP_TEST_AVATAR_ROOT=/path/to/talking-avatar-engine \
VP_TEST_AVATAR_PYTHON=/path/to/talking-avatar-engine/.venv/bin/python \
uv run pytest -q tests/test_lipsync_batch.py
```

This test uses synthetic video/audio and the actual package bridge with its local
simulator. A successful test does not authorize or prove a new real GPU run.

The optional full-pipeline case `automatic_long_lost_ack` in
`tests/test_lipsync_pipeline_e2e.py` supplies 46 seconds of synthetic narration
with word timings. It exercises automatic batching, both owner approval gates,
a lost successful bridge reply followed by resume, and final landscape/portrait
renders. Assertions check one submission per child job, a silent joined presenter,
the original narration appearing once in the timeline, narration-aligned presenter
intervals, captions, output dimensions and duration. This is simulator evidence;
human approval of real media and real-model quality remain separate acceptance steps.

Run this case with the same `VP_TEST_AVATAR_ROOT` and `VP_TEST_AVATAR_PYTHON`
settings as above:

```sh
uv run pytest -q tests/test_lipsync_pipeline_e2e.py -k automatic_long_lost_ack
```

Allow several minutes for FFmpeg preparation and final renders. Use a temporary
directory on a disk with sufficient free space when `/tmp` is memory-backed;
both `TMPDIR` (FFmpeg working copies) and pytest's `--basetemp` can be set.
