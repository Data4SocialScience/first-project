# Operational Resilience: Recovery, Quarantine, Kill Switch, and Deletion

This document defines disaster recovery, failure isolation, spending safeguards, and data deletion procedures (brief §5.11, §5.16, §8).

---

## 1. Spend Ledger & Kill Switch

The spend ledger maintains a strict state machine preventing double-charges and runaway API costs:

```text
ESTIMATED → RESERVED → SUBMITTED → SETTLED
                         ↘ RECONCILING → SETTLED | RELEASED | FAILED
```

### Emergency Kill Switch
If total daily spend breaches the configured cap (`daily_spend_cap_minor`, default $75.00) or an operator triggers the kill switch:
1. All new paid reservations and submissions are immediately blocked (`BUDGET_BLOCKED`).
2. In-flight operations already in `SUBMITTED` are allowed to transition to `RECONCILING` or `SETTLED`.
3. Workflows respond gracefully by attempting offline fallback or failing closed into human review.

---

## 2. Failure Handling & Reconciliation

- **Unknown Provider Outcomes**: If network drops after a paid API call is submitted, the stage raises `UNKNOWN_OUTCOME`. The activity enters reconciliation using the provider request ID (`provider_request_id`) or idempotency key. A blind retry is never permitted.
- **Quarantine**: If an artifact fails structural integrity checks or triggers repeated crashes, the job enters **Quarantine**. Quarantined jobs are excluded from automatic worker polling and flagged for developer inspection (`vp quarantine list`).

---

## 3. Disaster Recovery & Replay

- **Temporal Event History**: Top-level video production workflows are deterministic. In the event of a worker crash, Temporal automatically replays event history from the last completed activity.
- **Workflow Versioning**: Any workflow change that alters execution history must use Temporal workflow versioning (`workflow.patched`) to avoid breaking in-flight workflow replay.
- **Cache Recovery**: Artifact cache entries are content-addressed and tenant-scoped. If cache metadata is lost, stages can regenerate artifacts deterministically or locate existing objects by SHA-256 digest.

---

## 4. Rights-Driven Deletion Traversal

When a person or copyright holder withdraws consent (brief §5.16):
1. **Lineage Traversal**: The system recursively traverses artifact parent-child lineage edges originating from the revoked asset.
2. **Reference Counting**: Checks whether child artifacts are referenced by other authorized jobs.
3. **Artifact Removal**: Deletes all exclusively derived media objects, transcripts, and embeddings from the object store.
4. **Audit Fact**: Writes an immutable, non-sensitive audit log entry recording deletion timestamps and content hashes (without retaining the deleted media bytes).

---

## 5. Remote-GPU Pod Lifecycle & Operational Runbook

When dispatching heavy visual generation (open footage or avatar models) to rented remote GPU pods (e.g. RunPod, Lambda, Vast.ai):

1. **Pod Startup & Health Check**:
   - The reference pod service runs via `startup.sh` on port 8000.
   - The local worker checks readiness via `GET /health` (asserting `status == "ready"` and model revision matches the manifest) before job submission.
2. **Asynchronous Execution Protocol**:
   - **Submit**: Worker issues `POST /jobs` passing model ID, pinned revision, and input artifact payloads. Returns `job_id`.
   - **Poll**: Worker polls `GET /jobs/{id}` with exponential backoff (initial 2s, max 15s). Status moves from `QUEUED` → `RUNNING` → `SUCCEEDED` (or `FAILED`).
   - **Artifact Fetch & Deletion**: On `SUCCEEDED`, worker calls `GET /jobs/{id}/artifacts/{name}`. Upon verified SHA-256 download, worker calls `DELETE /jobs/{id}` which permanently removes inputs and outputs from pod disk `/tmp/vp_pod_jobs/`.
3. **Cancellation & Timeout Handling**:
   - If workflow times out or user cancels, worker issues `POST /jobs/{id}/cancel`. The pod terminates inference processes and releases VRAM immediately.
4. **Ledger Accounting**:
   - The pod reports `gpu_seconds` in the completion response.
   - The spend ledger settles costs using versioned GPU hourly rates (e.g. $0.40/hr for RTX 4090 = $0.000111/sec).

