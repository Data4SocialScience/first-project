# Offline lip-sync operator example

Reproducible private kit for the normal Content Engine entry point
(`vp rehearse`) with Talking Avatar on a **fake** backend. Proves preparation,
both editorial approvals, resume, and final export inspection. Does **not**
prove visual lip-sync quality or authorize paid HF Jobs.

## 1. Prepare a private run directory

From the Content Engine checkout:

```sh
export VP_TEST_AVATAR_ROOT=/absolute/path/to/talking-avatar-engine
export VP_TEST_AVATAR_PYTHON=/absolute/path/to/talking-avatar-engine/.venv/bin/python

uv run python scripts/prepare_lipsync_operator_run.py \
  --destination /absolute/private/lipsync-operator-run \
  --presenter video \
  --duration 46
```

Use `--presenter photo` for static-photo intake (writes a PNG and selects
`portrait_presenter_top`). Pass existing `--source` / `--photo` for reviewed
presenter media. Supplied `--narration` also requires matching `--transcript`
and `--timings`; the script will not invent captions for real audio.

The script writes `brief.yaml`, `stack.yaml`, `backend.json`, input hashes,
`COMMANDS.sh`, and `run_evidence.md` under the destination. Keep that
directory outside Git.

## 2. Run through both gates

Follow the printed `COMMANDS.sh`. Summary:

```sh
export VP_NETWORK_POLICY=deny
export VP_ALLOW_OWNER_MEDIA_EGRESS=1
export VP_DATABASE_URL=sqlite:////absolute/private/lipsync-operator-run/pipeline.db
export VP_RUN_APPROVALS_DIR=/absolute/private/lipsync-operator-run/run_approvals

uv run vp rehearse /absolute/private/lipsync-operator-run/brief.yaml \
  --work-dir /absolute/private/lipsync-operator-run/pipeline \
  --wait-approvals
```

Then `vp resume` → inspect/approve `approval1` → `vp resume` → inspect/approve
`approval2` → `vp resume` → `vp status`. Fake backends skip spend approval
files; paid HF Jobs still need independent run approvals and presenter
decisions (see `docs/LIPSYNC_INTEGRATION.md`).

## 3. Inspect outputs and evidence

Final masters live under the run `pipeline/outputs/`. After completion:

```sh
uv run python scripts/consolidate_lipsync_run_evidence.py \
  --job-id JOB_ID \
  --work-dir /absolute/private/lipsync-operator-run/pipeline \
  --db-url sqlite:////absolute/private/lipsync-operator-run/pipeline.db \
  --run-dir /absolute/private/lipsync-operator-run
```

That fills `run_evidence.json` / `run_evidence.md`. Paid A100 runs still use
`docs/LIPSYNC_TEST_RECORD_TEMPLATE.md` for human-only fields.

If interrupted after Avatar submission, keep the same destination and
`vp resume JOB_ID` — do not start a second job with the same inputs.

## Templates in this folder

| File | Role |
|---|---|
| `stack.offline.yaml` | `production: true` offline stack with `lipsync_avatar` |
| `backend.fake.json.example` | Fake Avatar backend shape |
| `brief.video.yaml.example` | Video presenter brief placeholders |
| `brief.photo.yaml.example` | Photo presenter brief placeholders |
