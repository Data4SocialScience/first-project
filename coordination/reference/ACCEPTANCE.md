# Acceptance criteria: content engine

A change is acceptable only if **every applicable** item holds. Cite evidence for each item in reviews.

## A. Safety invariants: never weakened

Removing, loosening or bypassing any of these without the owner's written approval means **REJECT**:

1. **Run approvals.** No paid or external call without an owner run-approval file; the cap is enforced; approvals cannot be reused.
2. **Spending.** Ledger reservation before sending; the run budget cap; the paid-repeat guard (a call that may already be paid is never sent again).
3. **The two human gates.** Approval 1 (script) and approval 2 (preview) are always required; nothing auto-approves outside tests. Approvals are bound to the script and evidence hashes.
4. **Network.** The default policy is `deny`; host allowlists live in `config/providers.yaml`; no new host without the owner's approval.
5. **Secrets.** Keys come only from environment variables; log and URL redaction stays in place; no key in files, logs, artifacts or the database.
6. **QC thresholds.** Technical QC (black, freeze, silence, loudness of −14 LUFS, true peak at most −0.5 dBFS against a −1 target), edit QC and policy QC are not loosened.
7. **Editorial checks.** Strict checks stay the default. The evidence review fails closed on unsupported or conflicting claims. A fact is never relabelled as opinion to pass. Test mode (`strict_checks: false`) is never uploadable.
8. **Publishing.** Dry run by default. The YouTube uploader stays private-only and refuses test-mode jobs.
9. **Synthetic disclosure** is preserved from the brief.

## B. Engineering

1. **Tests.** Each behaviour change has a focused test that fails without the change. Mocks must fail when a stage doesn't receive the input it needs.
2. **Full suite.** It passes from a fresh clone, on Windows and on Linux (CI). Report the counts.
3. **Lint and format.** No new lint errors in the changed lines. The existing baseline on `main` is red, so compare against `main` and don't blame the pull request for old warnings.
4. **Commit hygiene.**
   - One purpose per commit, with an honest message.
   - Formatting and autofix changes go in their own commit or pull request.
   - No history rewriting on shared branches.
5. **No silent fallback.** A failure is a typed error, never a stub, placeholder or fake success.
6. **Documentation.** User-facing behaviour changes update the relevant doc (`docs/`, `README.md`, `HANDOFF.md`).
7. **Data hygiene.** No media, databases, run data or personal data committed.

## C. "Done" for a pipeline milestone

A milestone is done only when **all** of these hold:

1. B1–B7 pass.
2. **A real run** produced the video through both human gates, under an owner-approved cap.
3. The output passes technical, edit and policy QC with unchanged thresholds.
4. **The owner's score is at least 8/10**, recorded against the exact file name and SHA-256.
5. **Consistency:** 3 consecutive real runs succeed, on at least 2 different topics. For the first milestone after a big change, 1 run is acceptable, noted as provisional.
6. **Cost per finished minute**, by ledger and checked against the provider dashboards where possible:
   - **Without avatar:** at most about $1 per finished minute.
   - **Avatar portion:** at most **$1.00 per avatar-minute for presenter scenes of 20 s or longer.**
     - Report shorter scenes separately: every GPU job pays about 1.5–2.5 minutes of startup, so short scenes cost much more per minute.
     - The long-term goal is $0.60 per avatar-minute (the repository's `avatar_cost_per_accepted_minute_minor: 60`). Batching several scenes into one GPU job is the engine-side change that would reach it.
     - Measured reference: about $0.61 per minute for a 45 s scene, and about $0.84 per minute for a 20.7 s demo.

   These are starting thresholds, identical in the avatar kit. The owner may adjust them after measured runs.
7. **The claims in the developer's report** are all VERIFIED or explicitly marked UNVERIFIED. None are FALSE.

## E. Commercial readiness

The goal is a commercial, automated video system. Score `COMMERCIAL_READINESS.md` at every milestone and whenever "production-grade" is claimed.

- A pull request must not **regress** a MET item. For example, it must not add a non-commercial dependency, a free-tier-only production path, an undisclosed AI asset, or a manual step in an automated flow.
- Such a regression is at least **FIX BEFORE MERGE**.

## D. Avatar integration

See `ADAPTER_REQUIREMENTS.md`. Integration is done only when:

- C holds;
- a real video contains at least one LatentSync presenter scene, placed at the right narration interval;
- the avatar evaluator has signed off on the engine side.
