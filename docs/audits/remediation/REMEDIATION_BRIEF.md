# Remediation brief: video_pipeline, post-audit

An independent audit of commit `300feb2` is complete. Read all of it before touching code:

`C:\Users\L14\Documents\content-engine-full-pipeline\evaluation\` — `EVALUATION_REPORT.md`, `findings.json` (28 findings: 1 critical, 13 high, 9 medium, 4 low, 1 info), `method.md`, `verification_log.md`, `evidence\`.

The evaluation directory is read-only for you. Do not modify, validate, re-package or copy it.

## Standing position

- **M4.5 spending is suspended** until P0 and P1 are cleared and independently re-audited.
- **No new features, no new milestones, no new tags.** Fix only what is listed here.
- The audit's verdict is accepted: individual mechanisms are often sound, but the controls that make them trustworthy are not on the path a user runs, and several checks cannot fail.

## Working rules, applied to every single fix

1. **Failing test first.** Write a test that reproduces the defect and fails on current code. Show me it failing. Then fix, and show it passing.
2. **Re-run the auditor's own reproduction** from `findings.json` for that finding, and record the result verbatim.
3. **Never fix by weakening.** Do not relax an assertion, delete a check, or narrow a test to make something pass.
4. **Fresh clone is the only definition of green.** Clone to a temp directory and run the full check set there. Output from your working tree does not count.
5. **`STATUS.md` honesty.** Nothing is `REAL (pipeline)` unless it works through the path a user runs and does what the row claims. "Is it called?" is not the test; "does it do what it says?" is.
6. If you believe a finding is wrong, say so with evidence rather than silently skipping it.

## P0 — the repository does not work at all

Nothing else matters until these three are done.

- **F01 — The renderer has never been committed.** `.gitignore:23` (`media/`) excludes `src/vp/media/`: `ffmpeg.py`, `renderer.py`, `captions.py`, `interchange.py`. No tag `m0`–`m5` contains them. A fresh clone fails collection, mypy and ruff. Fix the ignore rule so it matches only generated media, commit the package, and audit the whole `.gitignore` for the same class of mistake. Then prove a fresh clone is green, and confirm CI runs that same check set from a clean checkout.
- **F02 (CRITICAL) — No spend control is in the paid-call path.** The approval check in `src/vp/providers/http.py:126` only applies `if self.run_id is not None`, and nothing sets `run_id`. The kill switch is consulted only by `LedgerService.submit()`, which no adapter calls, and `max_budget_minor` is checked for presence, not amount. Put the ledger in the call path: reserve before sending, enforce the kill switch, enforce the budget amount, settle against reported usage, and **refuse to send when `run_id` is missing**. Reproduce the auditor's probe (kill switch on, one-minor-unit budget, five POSTs) and show every call refused.
- **F03 — The tooling writes its own owner approvals.** `vp demo dry-run-m45` and `tests/test_remote_gpu.py` create `approved_by: "owner"` files; four exist in the tree now. Delete them. Move approval records outside `artifacts/`, and make it impossible for the pipeline, any CLI command or any test to create one.

## P1 — controls that exist but are not connected

- **F05 — Configuration cannot swap any provider.** `pipeline.py` hard-codes 23 adapter IDs, discards the result of `validate_profile(...)`, and records the profile hash as provenance for adapters that never ran. This is the defining requirement of the whole design (brief §2.3). Select adapters from the frozen profile, honour `fallbacks` and `max_repairs`, and add a test that swaps a binding and asserts on the adapter ID recorded in the stage run.
- **F06 — Three QC checks cannot fail.** `-loglevel error` suppresses `blackdetect`, `freezedetect` and `silencedetect`, and `-an` drops the audio path. A 12-second all-black silent file passes all three. Fix the invocation and prove each detector fails on a deliberately bad fixture.
- **F07 — QC never gates.** Policy QC returned `fail` with `publishing_blocked: true`, and the job still recorded approval 2, rendered the master and finished as delivered. Make a failed technical, edit or policy check stop the job before approval 2 and before the master render. QC the master and the 9:16, not only the proxy.
- **F08 — Approvals are self-granted.** The CLI defaults to `--auto-approve` with `decided_by="cli:auto"`, `--wait-approvals` rolls the job back, and no human approval command exists. Provide `vp approve`, make jobs resumable across an approval, and remove auto-approval as the default.
- **F09 — Burned captions show raw markup.** `captions.py:68-74` joins words with `\k0` outside the override braces and wraps the line in an extra `{…}`, so libass draws the markup. Fix the ASS builder for both LTR and RTL, and replace the tautological pixel test (which passes on a render with no captions at all) with one that fails on literal `\k` or stray braces in the frame.
- **F13 — Policy QC fails open.** A job with no owner inserts passes with `publishing_blocked: false` while every asset is an unlicensed fixture. Require a rights record for **every** included component, and make the disclosure decision real rather than hard-coded to pass.
- **F14 — Edit QC ignores what it claims to check.** An owner insert moved 7 s off its anchor, with its treatment changed and all caption margins set to 0, passed. Check anchors, treatments and safe areas for real.
- **F10 — "Grounded research" certifies fabricated sources.** Invented URLs become source records whose "content hash" is the hash of the LLM's own text, and are marked `supported`. A blocked fetch is swallowed and also marked `supported`. Nothing may be `supported` unless the content was actually retrieved and hashed; a blocked or failed fetch must fail closed.
- **F12 — The voice adapter would narrate JSON.** It sends the script artifact's raw bytes, escape codes included, truncated at 5,000 characters, which is 11% of an 8-minute Urdu script. A 402 refusal becomes a 0-byte "success" at $0. Send the narration text, never the artifact JSON; make truncation an error rather than a silent cut; make a provider refusal a typed failure.
- **F04 — The external adapters are mocks in shape only.** Seven of eight produce results that fail their own contract validation *after* the HTTP call, every request carries the literal header `Bearer <from-secret-store>`, only `example.api.local` is reachable, the script writer discards the LLM output for a hard-coded template, and the shot planner and metadata adapters never call the LLM at all. Validate results against their contracts inside the adapter tests, load real credentials from the secret store, and make the host configurable per environment.

## P2 — after P0 and P1 are signed off

- **F11** Remote-GPU pod: reject job IDs that escape the work directory (a `job_id` of `..` allowed a read and a recursive delete outside it), remove the committed default token `mock-gpu-token`, stop binding plain HTTP on `0.0.0.0`, and measure GPU-seconds instead of computing `0.45 × duration`. This component is intended to receive the owner's face and voice.
- **F20** Long videos: an 8-minute master exceeds the renderer's hard-coded 300-second timeout, with FFmpeg peaking near 6.9 GB. Report measured time and memory for an 8-minute and a 20-minute master on this machine, then set limits from those measurements.
- **F15** Logging: `_redact` raises on every string and is wired nowhere, so the pipeline emits no structured logs. Header redaction misses `xi-api-key`.
- **F17** Ledger: settled spend is double-counted, a daily-cap breach does not trip the kill switch, the test matches only message text, and there is no concurrency control.
- **F16** The avatar benchmark hard-codes `status: PASS` and its "frozen narration" is 1 KB of zeros.
- **F18** Review edits create versions nothing can render, and do not invalidate approvals.
- **F19** 9:16 is a centre crop that overrides the owner insert's declared blur-fill, never flags a scene and is never QC'd.
- **F21** The stock adapter accepts licence "unknown", stores a 403 HTML page as `video/mp4`, and mangles queries containing `&` or `#`.
- **F22–F27** Manifest flags nobody reads; documentation describing controls that do not exist; a cache key containing `job_id` so nothing is ever reused; migration 0001 being `create_all()`; shallow deletion traversal; the repo's brief copy not being verbatim.

## Reporting

Report after P0, after P1, and after P2. Each report gives, per finding ID:

- what changed, with file and line;
- the test that now covers it, and proof it failed before the fix;
- the auditor's reproduction result, rerun;
- fresh-clone check-set output;
- anything you disagree with, and why.

After P1 an independent re-audit runs against your committed state. Assume every claim you make will be tested.
