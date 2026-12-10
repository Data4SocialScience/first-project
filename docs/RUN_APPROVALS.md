# Human Authorization & Run Approvals Procedure

This document specifies the human procedure for authorizing paid external API and provider runs in `video_pipeline`, satisfying the human-in-the-loop control requirements.

---

## 1. Security Invariant: No Self-Written Approvals

The pipeline and the `vp` commands do not create a run approval record. `vp run` creates the job and prints an unfilled template. It does not run a stage, and it does not write the file. There is no `--auto-approve-run` flag.

A file's bytes are always written by software. What matters is a human decision that demonstrably comes first. The one-prompt session (`scripts/vp_once.py`) may write `run_approvals/<job_id>.json` only when all of these are true:

- Standard input and standard output are both terminals. A pipe, including `echo yes |`, is refused with exit code 2. Scripted answers cannot launch the real `vp` command, including a paid profile.
- The person has typed an exact `yes` to the brief. `yes, but…`, an empty line, and end of file are not a yes. When the gate screen contains `WARNING`, only the full word `yes` accepts it. `y` remains enough on a clean gate.
- A later prompt, separate from the brief, states the amount, currency, approver, text provider and model, voice, stock source, and the three-hour expiry. The person authorizes it by typing the cap as `$2.00` (two decimal places, matching the cap). A name, a bare number, `$2`, or `yes` does not authorize it.
- The file records `tty: true`, `created_at`, `expires_at` (three hours, not the end of the UTC day), `approved_by`, `text_provider`, and `text_model`.
- Before every resume, the session checks the time left and prints the minutes remaining. Under 20 minutes left, or an expired file, stops the session and does not start the next stage.
- `--seen-hash` checks that the checkpoint bundle still matches the hash printed by `vp approvals show`. It detects drift between that screen and `vp approve`. It is not proof that a person read the screen. A manual `vp approve` without the flag still records the decision when the stored bundle matches. The master render separately refuses a stale Approval 2 bundle.

`run_approval(run_id)` still rejects a file inside any directory named `artifacts`. A test may write a file to prove this writer. A test must not use that file to make a provider call.

---

## 2. Where the Approval Record Lives

Run approval records live exclusively in the root directory:
```
run_approvals/{run_id}.json
```
For example, for run ID `run_m45_prod_01`:
```
video_pipeline/run_approvals/run_m45_prod_01.json
```

---

## 3. Approval Record Schema and Contents

The approval file must be a JSON object containing the following required and optional fields:

| Field | Type | Required | Description |
|---|---|---|---|
| `provider` | string | **Yes** | Authorized provider identifier (e.g., `"openai"`, `"elevenlabs"`, or `"*"` / `"example"` for multi-provider jobs) |
| `max_budget_minor` | integer | **Yes** | Upper spend ceiling in minor currency units (e.g., cents). E.g., `500` = $5.00 USD. Must be strictly positive. |
| `currency` | string | **Yes** | Currency code, typically `"USD"`. |
| `purpose` | string | **Yes** | Human description of why this spend is authorized (e.g. `"Production M4.5 render: Urdu Fast Explainer"`). |
| `approved_by` | string | **Yes** | Identity of the human authorizer (e.g. `"owner:human@example.com"`). Cannot be empty or automated dummy strings. |
| `expires_at` | string (ISO-8601) | **Yes for a paid call** | Absolute UTC timestamp after which this authorization is void (e.g. `"2026-09-27T00:00:00Z"`). A call with `estimated_minor > 0` is refused when this field is missing, unparseable, or in the past. |
| `consumed` | boolean | Set by runtime | Initially `false` or omitted. Marked `true` once the run has completed or spent against this authorization. |
| `consumed_at` | string (ISO-8601) | Set by runtime | UTC timestamp when `consume_run_approval()` recorded execution. |

### Example Valid Human Approval File:
```json
{
  "provider": "openai",
  "max_budget_minor": 1000,
  "currency": "USD",
  "purpose": "Authorized run for weekly explainer episode 42",
  "approved_by": "alice@studio.com",
  "expires_at": "2026-09-27T12:00:00Z",
  "consumed": false
}
```

---

## 4. Run & Budget Scoping

- **Scoped to Exactly One Run**: The filename must match the `run_id` parameter passed to the pipeline or HTTP client. A run approval cannot be reused across different runs.
- **Budget Enforcement**: The HTTP client and ledger track reserved and committed spend for `run_id`. If accumulated spend plus pending reservations exceeds `max_budget_minor`, subsequent paid calls are rejected with `PipelineFailure(SPEND_LIMIT_EXCEEDED)`. The job total includes earlier days of the same job. OpenAI and Gemini reserves use the output cap sent on the request plus a web-search fee. Settlement writes the token counts, search calls, or ElevenLabs character credits into the ledger evidence. A response with no usage keeps that reserve instead of recording zero.
- **Zero-Spend / Missing ID Refusal**: If a paid provider call is initiated without a valid `run_id`, or if the approval record is missing from disk, `ProviderHTTPClient` refuses the outbound network request before touching the wire.

---

## 5. Expiration and Consumption Lifecycle

1. **Pre-flight Validation**:
   When `run_approval(run_id)` is invoked:
   - Validates existence and schema.
   - Checks `expires_at`: if `now > expires_at`, rejects the run with `SPEND_LIMIT_EXCEEDED` ("Run approval expired").
   - Checks `consumed`: if `consumed == True`, rejects the run with `SPEND_LIMIT_EXCEEDED` ("Run approval already consumed").
2. **Consumption**:
   Upon completion of the run or paid stage processing, `consume_run_approval(run_id)` is called:
   - Atomically updates `run_approvals/{run_id}.json` with `"consumed": true` and `"consumed_at": "<timestamp>"`.
   - Prevents replay attacks or subsequent unauthorized invocations under the same run identifier.

---

## 6. Standard Human Operator Workflow

To authorize a real run:

1. **Generate or choose your run ID**: e.g., `job_20260926_m45`.
2. **Create the file**:
   ```bash
   cat << 'EOF' > run_approvals/job_20260926_m45.json
   {
     "provider": "*",
     "max_budget_minor": 1500,
     "currency": "USD",
     "purpose": "Milestone 4.5 validation run",
     "approved_by": "operator@company.com",
     "expires_at": "2026-09-27T18:00:00Z",
     "consumed": false
   }
   EOF
   ```
3. **Execute the pipeline** specifying `--run-id job_20260926_m45`.
4. **Inspect Consumption**: Once the job runs, verify that `consumed: true` has been recorded.
