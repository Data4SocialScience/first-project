---
name: agents-plan-first
description: "How Raza wants agent prompts written for the content/avatar engine - goals not micro-steps, agent plans first, coordinator approves the plan"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 9fb99644-d710-49de-a26e-94ce9ab1c5e1
  modified: 2026-12-24T04:50:50.023Z
---

When writing a prompt for another agent: state goals, facts and limits, no micro-instructions. The agent must write a plan first and stop; I (coordinator) review and approve the plan before it works. Raza starts the agents and relays messages.

**Why:** Raza said so on 2026-12-24 ("always, ask the agent to plan first, don't give micro instructions.. and then approve its plan").

**How to apply:** Plans go in `evaluation_system/plans/`, prompts in `evaluation_system/reviews/`. Also keep `evaluation_system/COORDINATOR_HANDOVER.md` current after every merge, plan approval or owner decision, so a new coordinator can take over when my context fills up. Isa is away and unreachable 2026-12-24 to about 2027-01-07 (do not write messages for him or wait on him); new agents do the fixes meanwhile. Related [[content-avatar-coordinator]].
