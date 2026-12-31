# Note for Eesa: make CI run the tests (2026-11-27)

Neutral and self-contained; safe to forward.

## Problem

In `content-engine-video-pipeline`, the `ci` workflow stops at its first step, `ruff check .`, because `main` already has about 490 lint errors. So no tests, type checks or migration checks run on any pull request. Every PR, including #6, is currently unverified by CI.

## What to do (one small PR, before further #6 work)

1. **Tests must always run.** Put lint and tests in separate jobs (or use `if: always()`), so a lint failure never hides test results.
2. **Lint only what a PR changes.** On pull requests, run `ruff check` and `ruff format --check` on the changed Python files only. New code must be clean; the old backlog doesn't block.
3. **Fix the two tests that already fail on `main`:** the hard-coded `2026-10-` date, and the test that expects `vp` on PATH.
4. **Keep it small.** No feature changes and no mass reformatting in this PR. If you want to clear the lint backlog, do it later in its own mechanical PR (autofix only, no behaviour changes, nothing else mixed in).

## Proof wanted

- A link to the CI run on this PR showing pytest executed, with the pass/fail/skip counts.
- Then rebase #6 on it so #6 gets a real CI result too.

## Also: video format (replaces the advice of 2026-11-09)

Vertical (9:16) is **not** made by cropping the 16:9 render any more. Presenters are recorded in 4K; prepare a native 1920×1080 and a native 1080×1920 input from the same take, and lip-sync each format separately. Please drop the crop approach.
