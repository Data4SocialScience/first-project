# Milestone evaluation: real end-to-end run

Use this when the developer says a milestone is complete (for example, "an avatar scene in a full video").

## Before running

1. Run a PR-style review of the milestone commit (`PR_REVIEW.md`). The full suite must pass first.
2. Make a **separate run folder** for evaluation runs, for example `C:\Users\L14\Documents\vp_eval_run`, as a clone checked out at the milestone commit. Never use the developer's folders or `vp_run`.
3. **Ask the owner for approval:**
   - show the brief, the profile and the exact run-approval file, with its cap;
   - for avatar runs, also show the GPU job details and its cap;
   - wait for an explicit yes.
4. Check that the keys are present, printing only true or false. Turn network access on **only in this session**.

## The run

5. `vp run <brief>`, then the run-approval file (after the owner's yes), then `vp resume`.
6. **Approval 1:** show the owner the full `vp approvals show ... approval1` output. **The owner decides.** Do not approve unless the owner gave a written delegation with conditions.
7. **Approval 2:** show the preview path and the approval-2 output. **The owner decides.**
8. Run the final render, then collect the outputs.

## Checks after the run

- **Probe** the master and the vertical: duration, resolution, frame rate, audio and video stream lengths.
- **Scan** for black, freeze and silence, and measure loudness and true peak.
- **Frames:** look at frames every 2–3 s, plus dense samples around caption changes and shot changes. Check:
  - right-to-left captions in time with the voice;
  - footage that matches each sentence;
  - no repeated clips;
  - no unsuitable content.
- **Avatar scenes:**
  - placed at the right interval;
  - lip-sync checked at the start, middle and end of each scene;
  - no frame-rate drift;
  - correct vertical framing;
  - the narration is still canonical (compare the audio hash or the waveform at that interval).
- **Cost:** ledger spend per provider, and cost per finished minute and per avatar-minute. Compare with the provider dashboards; the owner provides them.
- **Developer claims:** mark each one VERIFIED, UNVERIFIED or FALSE.

## Scorecard (`reviews/YYYY-MM-DD_MILESTONE_<name>.md`)

```
# Milestone <name> — commit <sha> — job <id>
Outputs: <paths> + SHA-256
Spend: ledger <$> (per provider) | dashboard-checked: yes/no
Cost/finished minute: <$>   Cost/avatar-minute: <$>
Technical QC: pass/fail (details)   Edit QC: …   Policy QC: …
Frame review: <findings with timestamps>
Avatar checks (if any): placement / sync start-mid-end / fps / vertical / canonical audio
Owner score: __/10 (owner fills)   Owner notes:
Consecutive real successes on this milestone: n of 3 (topics: …)
ACCEPTANCE C/D status: met / not met (which items)
Engine-side issues for the avatar evaluator: …
Commercial readiness: scored in reviews/YYYY-MM-DD_COMMERCIAL.md (top 3 blockers: …)
Verdict: MILESTONE MET | PROVISIONAL | NOT MET
```

Add one line to `reviews/LOG.md`.
