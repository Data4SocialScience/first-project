# Private A100 lip-sync test record

Keep the completed record with the private run evidence. Do not commit source
media, rendered video, credentials, private request/spec files, storage URLs, or
owner-identifying details. Reference private evidence by access-controlled path
and record hashes where possible.

## Run identity and authorization

- Run date/time (UTC):
- Operator:
- Pipeline branch and commit:
- Avatar package branch and commit:
- Pipeline job ID:
- Package identity (hash only):
- Execution attempt ID:
- Provider job ID:
- Approval reference and approver:
- Authorized maximum spend: **$1.80 USD**
- Number of paid submissions authorized: **1**
- Final provider charge and currency:
- Hugging Face billed GPU seconds/minutes:
- Remaining credit/budget after run:
- Run status (`SUCCESS` / `FAILURE` / `UNKNOWN`):

## Runtime and model

- HF runtime/job flavor:
- GPU model and count:
- GPU memory:
- Driver, CUDA, PyTorch versions:
- Container/image digest:
- Model name and immutable revision:
- Inference settings (steps, chunk size, cache settings, seed):
- Package processing version:
- Any cold start, model download, retry, recovery, or cancellation:

## Input and timeline

- Private source reference and SHA-256:
- Source duration, dimensions, codec, pixel format, frame rate:
- Private narration reference and SHA-256:
- WAV sample rate, bit depth, channel count, duration:
- Scene interval and approved output duration:
- Timeline/frame mapping method and version:
- Output frame count and exact frame rate:
- Number of inference segments; frames per segment:
- Model-only padding or cadence conversion details:

## Timing and GPU use

Record wall time and GPU-active time separately. Use provider/job evidence for
billed time; do not infer charges from local elapsed time.

| Component | Wall seconds | GPU-active seconds | GPU peak memory | Notes / evidence |
|---|---:|---:|---:|---|
| Queue wait | | n/a | n/a | |
| Runtime startup / container initialization | | | | |
| Input fetch / verification | | | | |
| Scene and audio preparation | | | | |
| Model download / load / warmup | | | | |
| Inference, segment 1 | | | | |
| Inference, segment 2 (add rows as needed) | | | | |
| Postprocess / reconstruction | | | | |
| Delivery encode / mux | | | | |
| Output upload / persistence verification | | | | |
| Final validation | | | | |
| Pipeline bridge and artifact import | | n/a | n/a | |
| **Total** | | | | |

- Longest wall-time component:
- Highest GPU-active component:
- Estimated or observed GPU utilization, if measured:
- Provider billed duration and charge evidence:
- Any idle GPU time and likely cause:

## Technical and visual review

- Full decode passed:
- Expected video stream, dimensions, codec, pixel format, frame rate, frame grid:
- Audio stream and A/V duration checks:
- Output SHA-256:
- Output private evidence location:
- Human reviewer and review date:
- Lip-sync observations with timestamps:
- Face/identity consistency observations:
- Mouth/teeth, jitter, temporal stability, framing, watermark observations:
- Overall result and follow-up needed:

## Evidence and incidents

- Provider job page/log reference:
- Package run manifest / component timing evidence:
- Bridge record reference:
- Pipeline `pipeline_result.json` reference:
- Ledger reservation/settlement reference:
- Errors, interruptions, unknown outcomes, or recovery actions:
- Deviations from approved inputs/settings/budget:

If the result is `UNKNOWN`, preserve the work directory and all provider/package
records. Do not create another paid submission; recover only the same recorded
identity and execution attempt.
