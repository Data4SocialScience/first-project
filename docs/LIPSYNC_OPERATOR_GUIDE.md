# Run Content Engine with Talking Avatar

Content Engine owns the script, canonical narration, editorial timeline, captions,
approval gates and final exports. Talking Avatar owns presenter preparation,
LatentSync execution and provider recovery. Both checkouts and their separate
Python environments are required on the same host for the current local bridge.

The steps below use a supplied presenter video. For an animated image, first
prepare its animation as a presenter video, then supply that video in the same
way. This guide does not claim automatic photo animation inside Content Engine.

With a real profile of this route the person appears only with the style `portrait_presenter_top`,
in the extra vertical video of a long-form job (`render_short: true`); a short in
that style is refused, also in the offline rehearsal, so give the kit a 1920x1080
source.

## 1. Check the environments

From the Content Engine checkout, sync its locked environment with `uv sync`.
Prepare Talking Avatar using that repository's installation instructions; the
selected interpreter must expose `python -m lipsync`. Install FFmpeg and FFprobe
and record their absolute paths. Keep private media, requests, backend files and
run evidence outside Git.

The Linux examples below use shell variables. On Windows, set the equivalent
environment variables in PowerShell and use the Avatar environment's
`Scripts/python.exe` rather than `.venv/bin/python`.

## 2. Prove the local bridge without GPU spending

Set these paths to the installed Avatar checkout and interpreter:

```sh
export VP_TEST_AVATAR_ROOT=/absolute/path/to/talking-avatar-engine
export VP_TEST_AVATAR_PYTHON=/absolute/path/to/talking-avatar-engine/.venv/bin/python
export VP_NETWORK_POLICY=deny

uv run pytest -q tests/test_lipsync_pipeline_e2e.py -k automatic_long_lost_ack
```

This test creates synthetic media, supplies 46 seconds of narration, splits it
automatically, deliberately loses a successful bridge reply and resumes the same
job. It exercises both approval gates, a silent joined presenter master, caption
generation, 1920×1080 landscape and 1080×1920 portrait exports. It checks that
each child job is submitted once and the original narration appears once in the
timeline. Test approvals are synthetic fixture decisions.

Allow several minutes. For a memory-backed or small `/tmp`, set `TMPDIR` to an
existing directory on a larger disk and pass a dedicated `--basetemp` directory
to pytest. Pytest clears the selected base directory; never point it at media
you want to preserve. Missing Avatar environment variables cause a skip.

The simulator does not animate a face or measure lip-sync quality. Real-model
quality must be reviewed separately on the actual delivered output.

## 3. Prepare a private run configuration

`vp run` accepts registered production profile names under `config/profiles/`;
arbitrary profile paths and fixture overrides are rejected. Offline examples use
`vp rehearse` with the fixed non-production `offline_lipsync_rehearsal` profile.
It requires network deny, a fake Avatar backend and a dry-run publisher. Resume
rechecks those constraints. Rehearsal job IDs and reports are labelled simulated.
No rehearsal setting grants network, publication or spending authority.

For a reproducible offline rehearsal, scaffold a private directory (media and
filled hashes stay outside Git):

```sh
export VP_TEST_AVATAR_ROOT=/absolute/path/to/talking-avatar-engine
export VP_TEST_AVATAR_PYTHON=/absolute/path/to/talking-avatar-engine/.venv/bin/python

uv run python scripts/prepare_lipsync_operator_run.py \
  --destination /absolute/private/lipsync-operator-run \
  --presenter video \
  --duration 46
```

Use `--presenter photo` for static-photo intake. Pass `--narration` / `--source`
/ `--photo` to reuse reviewed media instead of synthetic fixtures. Templates and
command notes live under `examples/lipsync-operator/`.

The prepared directory contains `stack.yaml`, `backend.json` (`kind: fake`),
`brief.yaml` with absolute paths and SHA-256 digests, `COMMANDS.sh`,
`config_hashes.json`, and `run_evidence.md`. Keep its fake providers and dry-run
publisher. Do not treat fixture licensing records as real media rights.

Hand-written briefs remain valid. A brief with a `lipsync` part must also say
`presenter: footage` or `presenter: photo`; without it the brief is refused,
because the video would be made without the person. Replace every absolute path
and hash before use. The backend file must already exist and follow Talking Avatar's backend
contract. A fake backend uses `kind: fake`, a private `root`, and
`ffmpeg`/`ffprobe` executable paths. See
`examples/lipsync-operator/brief.video.yaml.example` and
`brief.photo.yaml.example`.

Use `synthetic: true` for TTS narration and `false` for human narration. Audio must
be complete PCM16 WAV at 16000, 24000, 44100 or 48000 Hz, mono or stereo. The
supplied-narration path requires a nonempty transcript and matching word timings.
The timings JSON contains `word_timings`, with each word's `word`, `start_s` and
`end_s`; intervals must be ordered, nonoverlapping and within the WAV duration.
`target_duration_s` should match that narration. Hash the actual final input bytes.

Presenter input must meet Talking Avatar's 1080p landscape/portrait and supported
cadence checks, and cover the full requested narration interval. The batch path
does not loop short presenter clips. Over 45 seconds, automatic preparation
creates child requests under `scene-work/S1/<job_id>/`, `S2`, etc. Cuts use valid
word-ending pauses; the lower-level batch interface also supports detected audio
pauses when no word timings are available. Never remove required supplied
narration timings to try to enable that fallback.

For a real run, select the registered production profile
`ollama_cloud_elevenlabs_pixabay_lipsync` and use `vp run`, not `vp rehearse`.
Its Avatar binding has no fallback and still requires independent presenter,
processing and spending authority. The rehearsal profile cannot upload.

## 4. Run and review the two gates

Use the same work directory and database throughout the run. Prefer the
generated `COMMANDS.sh` from the prepare script. Equivalent outline:

```sh
export VP_NETWORK_POLICY=deny
export VP_ALLOW_OWNER_MEDIA_EGRESS=1
export VP_DATABASE_URL=sqlite:////absolute/private/lipsync-operator-run/pipeline.db
export VP_RUN_APPROVALS_DIR=/absolute/private/lipsync-operator-run/run_approvals
uv run vp rehearse /absolute/private/lipsync-operator-run/brief.yaml \
  --work-dir /absolute/private/lipsync-operator-run/pipeline --wait-approvals
```

Save the printed job ID. Replace `JOB_ID` below with it. Offline fake providers
do not need a spend approval file; paid HF Jobs still do. Inspect the first gate
before an authorized reviewer approves it:

```sh
uv run vp resume JOB_ID --wait-approvals
uv run vp approvals show JOB_ID approval1
uv run vp approve JOB_ID approval1 --by reviewer-name
uv run vp resume JOB_ID --wait-approvals
```

After resume reaches gate 2, inspect the preview and its QC reports, then approve
the exact reviewed version and resume:

```sh
uv run vp approvals show JOB_ID approval2
uv run vp approve JOB_ID approval2 --by reviewer-name
uv run vp resume JOB_ID --wait-approvals
uv run vp status JOB_ID
```

Focused offline proof of this CLI path (synthetic 10 s media, both gates):

```sh
VP_TEST_AVATAR_ROOT=/path/to/talking-avatar-engine \
VP_TEST_AVATAR_PYTHON=/path/to/talking-avatar-engine/.venv/bin/python \
uv run pytest -q tests/test_lipsync_operator_example.py
```

The CLI records the job's database and working directory. If that local record
is unavailable, pass `--db-url` explicitly; `resume` also accepts `--work-dir`.
Editorial gate approvals do not authorize paid Avatar execution. Real backends
still require their independent spending approvals, presenter reviews, egress
permission and rights evidence described in `LIPSYNC_INTEGRATION.md`. A batch
needs distinct approvals per paid part and an explicit aggregate allowance.

## 5. Recover and inspect delivery

If interrupted after submission or reporting `UNKNOWN_OUTCOME`, retain the same
job, input bytes, backend configuration and Avatar stores. Use `vp resume JOB_ID`
to recover the recorded attempts. Investigate the saved bridge/status evidence
before changing inputs or starting another job; a provider may already have
completed the request.

For completion, inspect the report's actual output paths and watch both master
and vertical videos. Check presenter visibility, caption readability, join
continuity, pronunciation, lip motion and audio throughout. Successful technical
checks do not establish perceptual quality. The final timeline should contain
the canonical narration once; the batch presenter master is silent.

After the job completes, consolidate machine evidence into the private run
directory:

```sh
uv run python scripts/consolidate_lipsync_run_evidence.py \
  --job-id JOB_ID \
  --work-dir /absolute/private/lipsync-operator-run/pipeline \
  --db-url sqlite:////absolute/private/lipsync-operator-run/pipeline.db \
  --run-dir /absolute/private/lipsync-operator-run
```

That writes `run_evidence.json` and refreshes `run_evidence.md` with input/config
hashes, batch boundaries, component timings, provider job IDs/submit counts, QC
summaries and final output paths/hashes. For paid A100 runs also keep
`LIPSYNC_TEST_RECORD_TEMPLATE.md` for human review fields the pack cannot fill.
Simulator evidence marks GPU time and paid cost as not applicable. Keep evidence
private, outside Git.

## Static-photo presenter input

Automatic intake also accepts `lipsync.photo` and `lipsync.photo_sha256` in place
of `source` and `source_sha256`. Supply a PNG/JPEG; do not include an explicit
`request_path` or video `source` with it. Keep the other package, backend, work,
store and limits fields. The original photo is snapshotted and fitted without
stretching into a silent 1920×1080 CFR25 video covering the full narration.

For narration over 45 seconds this full-duration source feeds the existing batch
splitter. Child requests use consecutive video/audio intervals. Per-part review,
identity, budget and approval checks still apply; no authority is generated by
photo preparation. No LivePortrait or new image-generation call is involved.

Photo preparation uses an exclusive directory lock. If interrupted, inspect the
saved work before removing a stale `prepare.lock` directory or selecting a new
work directory. Changed inputs or prepared bytes are rejected. A technically
valid photo is not automatically a suitable or cleared face; visual review is
required. Local source/batch-routing regression coverage is complemented by a
46-second offline cross-repo test: two batch requests, lost-reply recovery without
resubmission, both approval gates, captions, and landscape/portrait exports.
The portrait uses `presenter_top` with moving stock underneath; the landscape
uses stock footage. The simulator copies the prepared face video without lip
animation, so this proves orchestration, not visual lip-sync quality. An earlier
full-frame static simulator render correctly failed frozen-frame QC; those checks
remain enabled. Real-model visual acceptance remains separate.

Run the full offline photo proof with the local Avatar checkout and interpreter:

```bash
VP_TEST_AVATAR_ROOT=/path/to/talking-avatar-engine \
VP_TEST_AVATAR_PYTHON=/path/to/talking-avatar-engine/.venv/bin/python \
uv run pytest -q tests/test_lipsync_pipeline_e2e.py -k automatic_photo_long_lost_ack
```

## Engine revision and CI access

Paid intake and dispatch require the exact clean engine revision recorded in
`config/lipsync_engine.json`. It depends on the Avatar integration changes; do
not point at engine main until those changes are merged and the pin is reviewed.
Updating a pin is a deliberate compatibility change, not an automatic fallback.

The `avatar-offline` workflow checks out this pinned private repository and runs
same-attempt recovery tests with its local fake backend. Configure the repository
secret `AVATAR_ENGINE_DEPLOY_KEY` containing the private SSH deploy key with
read-only access to Talking Avatar. Pass it as checkout's `ssh-key`, retaining
the exact commit from `config/lipsync_engine.json` as `ref`. Checkout does
not persist credentials. Missing access or skipped integration cases fail the
job; a skipped test is not recovery proof. No provider or GPU calls are needed.

## Native landscape and portrait presenter footage

For quality-sensitive exports, record an approved 4K take with safe framing for
both orientations. Prepare separate 1920x1080 and 1080x1920 source files from
that take, review their face detail and hashes, and lip-sync each independently.
A 16:9 1080p crop contains only about 608x1080 pixels before enlargement; it is
not native 1080x1920 presenter detail. Upscaling does not restore that detail.

The adapter accepts either native canvas in an individual scene. The current
single-presenter pipeline still derives its portrait edit from one presenter
master; fully automatic dual-source/dual-inference export is not implemented.
It requires separate review, attempt identities and budgets for both sources.
Do not label an existing cropped portrait as independently inferred native output.
