# Next task for the development agent (round two findings)

An independent evaluation of `HEAD` (`fef12bb`) is complete. Read it before doing anything:

`C:\Users\L14\Documents\content-engine-full-pipeline\evaluation_round2\` — `EVALUATION_REPORT.md`, `remediation_verdicts.json`, `new_findings.json`, `test_suite_assessment.md`, `evidence\`.

That directory is read-only for you. Do not modify, validate, re-package or copy it.

Verdict: 21 of the earlier findings are genuinely fixed, and the freeze-detector work from the last round is accepted. Six new findings remain. Spending stays suspended.

## Scope limit

- Fix only the numbered items below. Do not refactor, redesign or improve anything else.
- Do not audit the codebase on your own initiative. If you think something else is broken, write it down, tell me, and wait.
- One commit per item, with a diff stat in your report.
- Every fix needs a test that fails on current code first. Show it failing.

## Items

1. **NF01, critical — approvals are never consumed.** `consume_run_approval()` at `src/vp/providers/http.py:112` is called by one test and nothing else. An approval record stays `consumed: false` forever, so a single authorisation can fund unlimited runs. Consume the approval at the point of use, make a consumed or expired approval fail closed, and prove a second run with the same approval is refused.

2. **NF02, critical — a rights failure still renders and exports the video.** At `src/vp/pipeline.py:968`, when `publishing_blocked` is true the code records approval 2 as `rejected` and then continues into the master and vertical renders, writing both to disk. Policy failure must stop the job exactly as technical and edit QC failures do. Prove it with a job whose fixtures lack rights: no master file, no vertical file, no delivery record.

3. **NF03 — a standing owner approval is sitting in the working tree.** `run_approvals/job_eval.json` grants $100, `provider: "*"`, valid until 2099, `approved_by: "owner"`, created 26 September during your own remediation work. It is untracked and gitignored, which is why your F03 test missed it: that test only looks in `artifacts/run_approvals/`. Delete the file, widen the test to every location an approval can be read from, and make it impossible for the pipeline, the CLI or a test to create one anywhere.

4. **NF04 — auto-approval is still the default.** `src/vp/cli.py:463` has `auto_approve: bool = typer.Option(True, ...)` for `vp demo offline-e2e`. `vp resume` correctly defaults to waiting; make the demo consistent, or state plainly why a demo command should differ and have it print that it is self-approving.

5. **NF05 — external adapters cannot authenticate or reach a real provider.** Every adapter sends the literal `Authorization: Bearer <from-secret-store>` and is allowlisted to `example.api.local` only, and nothing reads a secret from the environment or secret store. I accept that this was the M4 boundary. What I need now is the plan, in writing, not a rewrite: exactly what changes when I supply keys, which environment variables are read, how the host becomes per-provider configuration, and what stays disabled until I approve a run. Do not implement it yet.

6. **NF06 — long-form renders were never actually executed.** `test_f20` mocks FFmpeg and only checks the timeout arithmetic, while the demo script is fixed at about 11 seconds. Your P2 report gave measured figures for 8-minute and 20-minute masters (272 s at 6.4 GB, 688 s at 7.9 GB). Either produce the raw evidence for those measurements, or withdraw the numbers and re-measure with a real render.

## Verification for this round

- Full suite plus migrations, from a fresh clone, run twice, in normal and reverse order. Report all counts.
- State which of your own tests you changed, and why each change is not a loosening.

When that is green, stop and hand back. Do not start anything further.
