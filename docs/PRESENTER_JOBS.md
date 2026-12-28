# Presenter: set up once, new lips per video

Status 27 Dec 2026: built and tested offline. Never run on a GPU. Not connected to
`pipeline.py` yet; `vp run` still uses the proven route in `LIPSYNC_INTEGRATION.md`.

## Flow

1. **Set-up, once per person** (`vp.adapters.lipsync_presenters`)
   - Own video: `Presenter(library, id).set_up(engine, video, route="video")`.
   - Photo: `plan_photo(...)`, one paid job, then `set_up(engine, result, route="photo")`.
   - A person watches the base clip once: `approve(by=..., seen_sha256=...)`. Software never calls it.
2. **Per video:** `plan_video(...)` cuts all appearances and writes one plan per paid job (at most
   180 s of speech, each appearance at most 60 s, longer ones cut at a real pause). Each clip has up
   to 12 pictures extra on both sides, and the plan gives `face_area` for captions and zooms.
3. **Paid job** (`vp.adapters.lipsync_jobs`): `check`, `start`, `status`, `fetch`, `settle`,
   and `not-sent` after a stop just before sending.
4. Parts that a stopped job did not deliver: `plan_again(...)`, once, with a new approval.

## Before a paid job starts, all of this must be true

- The engine is the pinned, unchanged version (`config/presenter_engine.json`).
- `VP_NETWORK_POLICY=allow_listed` and `VP_ALLOW_OWNER_MEDIA_EGRESS=1`.
- A confirmed consent record covers every face and voice file, for this purpose and account.
- `run_approvals/presenter_<first 24 signs of the plan>.json` is written by the owner for exactly
  this plan and its highest cost. `check` prints what it must contain. It needs `expires_at`.
- The shared spend record exists, the kill switch is off, and today has enough left.

## Money

The highest possible cost is counted in the shared spend record (`vp spend status`) before the job is sent, although the job
runs outside `vp run`. It keeps counting until someone reads the billing page:

```powershell
uv run python -m vp.adapters.lipsync_jobs settle PLAN.json --config CONFIG.json --charged-cents 44 --by "NAME" --evidence "billing page: $0.44"
```

A job that was sent is never sent again. After a crash or a lost answer, `start` only looks for it.
If it cannot be found, it stops with `UNKNOWN_OUTCOME`: look at the Hugging Face jobs page. When the
job certainly never existed, the engine command `close-unsent` records who saw that, then `settle`.
A job that was counted but not sent can start again, and then counts on that day, or be given back:
`vp spend release presenter:<plan fingerprint> --by NAME --reason WHY`.

If `vp spend release` says the job is SUBMITTED although the program stopped before sending, run

```powershell
uv run python -m vp.adapters.lipsync_jobs not-sent PLAN.json --config CONFIG.json
```

It is free. It refuses when the engine's mark exists, when the job is on the Hugging Face jobs page,
or when it cannot look there. Otherwise it closes the way for this upload, corrects the spend record,
and prints the `vp spend release` command. A later `start` prepares and counts the job again.

`CONFIG.json` (keep it out of git): `{"engine": FOLDER, "python": ITS_PYTHON, "account": NAME, "bucket": NAME, "state": FOLDER}`
