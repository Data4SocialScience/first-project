---
name: phase-appropriate-testing
description: "Raza wants work done in the phase it belongs to: while setting up the design system, no heavy testing; tests come when screens are built in batches"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 6e296b46-d4a3-48fa-915f-fda0af92adca
  modified: 2026-10-22T05:22:10.996Z
---

Raza (22 Oct 2026): "every work should be done at a time when I am working on it." Current phase = setting up the design system; next phase = building screens in batches of ~10 from the user flow. He asked whether testing belongs now; I recommended deferring heavy verification (screenshot baselines of gallery mock-ups, 20× stability runs, mutation checks per fix, load tests, Linux CI baselines, physical projector/print tests, per-screen axe/focus walks) to the screen-batch / event-readiness phase, while keeping the existing cheap `npm run check` running.

**Why:** heavy per-fix verification made design-system work slow (hours per section); gallery screenshots will be replaced by real screens anyway.
**How to apply:** for design-system items, deliver component + tokens + docs and run the existing check once; don't add new heavy test suites unless asked. Build screen-level pieces (leaderboard, event overview, PROJ-01 graph screen) as components only; full screens come in the batches. See [[building-ecosystems-design-review]].
