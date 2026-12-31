# Content-engine evaluation system (owner's private files)

This folder is for the owner's evaluator only. It is **not** part of any repository and is never sent to the developer.

- **What it evaluates:**
  - `content-engine-video-pipeline` (the main pipeline);
  - the avatar **adapter** inside it;
  - end-to-end videos, including avatar scenes.
- **What it does not evaluate:** the internals of `talking-avatar-engine`. The avatar evaluator owns those.

## Files

| File | Purpose |
|---|---|
| `CLAUDE.md` | Loaded automatically in every session opened in this folder. It pulls in the charter, acceptance, risky files, adapter requirements and status. |
| `STATUS.md` | The current state: branches, pull requests, known defects, pending owner decisions. Updated after each review. |
| `tools/check_pr.py` | Automatic guard check: protected files, deleted tests, skips, token-like strings, media, threshold changes, new network hosts, production-profile changes. |
| `EVALUATOR_CHARTER.md` | The evaluator's role, rules and boundaries (loaded through `CLAUDE.md`). |
| `COMMERCIAL_READINESS.md` | Scorecard for turning the MVP into a commercial automated system: rights, platform policy, automation, unit economics, operations, quality at scale. |
| `ACCEPTANCE.md` | What "acceptable" and "done" mean for this repository. |
| `RISKY_FILES.md` | Safety-critical files. Any change to them gets extra scrutiny and needs the owner's sign-off. |
| `ADAPTER_REQUIREMENTS.md` | What the pipeline needs from the avatar engine and its adapter, and how to check it. |
| `PR_REVIEW.md` | Step-by-step pull-request review, plus the report template. |
| `MILESTONE_EVALUATION.md` | The real end-to-end run procedure, plus the scorecard. |
| `WEEKLY_SUMMARY_PROMPT.md` | A prompt for the weekly status check (for example as a scheduled task). |
| `reviews/` | One file per review or milestone. Never edited afterwards. |
| `reviews/LOG.md` | A one-line index of every review and verdict. |

## How to start an evaluator session

1. Open a **fresh** Claude Code session, working directory `E:\content-engine\coordination\reference`.
2. The rules load automatically from `CLAUDE.md`. Just give the task, for example: "Review PR #3 using PR_REVIEW.md."
3. The evaluator works in its own clone (see the charter) and writes its report to `reviews/`.

## Shared inbox with the avatar evaluator

`E:\content-engine\archive\documents\evaluation_inbox.md` holds engine-side issues and boundary changes. Both evaluators add entries there. The owner reads it and decides.

## Owner-only decisions

- Approving any paid run: ElevenLabs, Hugging Face GPU, or anything else that costs money.
- Scoring final videos.
- Changing anything in this folder's criteria.
