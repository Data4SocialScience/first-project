# Evaluation Harness & Capability Benchmarking

The evaluation harness is a first-class subsystem that allows plug-and-play comparison of competing models, providers, renderers, and editing styles against frozen, identical inputs (brief §2.3, §6).

The harness shares production contracts, artifact storage, and cost accounting, but runs under restricted permissions: **a benchmark run is structurally unable to publish or mutate external accounts**.

---

## 1. Isolation Mode & Single-Variable Attribution

- **Single-Variable Rule**: When comparing competing adapters (for example, two voice providers or two video generation models), exactly one capability is varied. All upstream inputs (script, timings) and downstream stages (edit plan, compiler, renderer) remain completely frozen.
- **`MULTI_VARIABLE` Flag**: Any run that varies more than one capability simultaneously is flagged as `MULTI_VARIABLE` and structurally excluded from single-capability score attribution.
- **Seeded Replicates**: For stochastic models, benchmark suites run across multiple configured seeds to measure variance and reliability. If an endpoint does not support seeds, `SEED_NOT_EXPOSED` is recorded.

---

## 2. Blind Review System

To prevent bias during human quality evaluation:
1. **Randomized Code Names**: Competitor clips are exported into review packages under randomized alphanumeric identifiers.
2. **Private Blind Mapping**: The lookup table mapping code names back to specific providers/models is stored in a private file excluded from Git (`review/private_mappings/`).
3. **Structured Human Scoring**: Evaluators score clips on:
   - Realism & Natural Motion (1–5)
   - Lip-Sync & Mouth/Teeth Quality (1–5)
   - Visual Defects with Timestamp Annotations
   - Keep / Reject / Publishable Flag
4. **Lane Reports**: The harness generates per-capability evaluation reports. It never computes a single global leaderboard across heterogeneous tasks.

---

## 3. Cost & Performance Metrics

- **GPU-Seconds per Video-Second**: Measures raw compute intensity for local and rented GPU models.
- **Cost per Accepted Finished Minute**: Accounts for generation cost, failed attempts, and repair operations.
- **Versioned Assumptions**: The reference value of `$0.60 per accepted avatar minute` is tracked as a versioned benchmark assumption (with source and verification date), not as an immutable platform constant.

---

## 4. Versioned Pricing Inputs, Subscriptions & Provider Pre-Flight Specifications

*Verified as of September 2026 against official provider documentation and pricing.*

### 4.1 Live Content-Provider Pricing & Subscriptions

| Provider | Model / Capability | Current Plan / Tier | Verified Rate | Billing Model | Minimum Out-of-Pocket Commitment | Source Documentation |
|---|---|---|---|---|---|---|
| **OpenAI** | `gpt-4o-mini` (Script, Review, Planning, Metadata) | Developer Tier 1 | • Input: $0.15 / 1M tokens ($0.00015/1k)<br>• Output: $0.60 / 1M tokens ($0.0006/1k)<br>• Cached: $0.075 / 1M tokens | Pure Pay-As-You-Go | **$5.00** one-time prepaid credit deposit (no recurring fee) | [OpenAI API Pricing](https://openai.com/api/pricing/) (Verified Sep 2026) |
| **ElevenLabs** | `eleven_v3` (Urdu TTS with Timestamps) | Starter Plan | • 30,000 credits/mo included<br>• Additional: ~$0.30 / 1,000 chars<br>• 1 char = 1 credit on `eleven_v3` | Monthly Subscription + PAYG Overage | **$6.00 / month** (Starter plan minimum for commercial use) | [ElevenLabs Pricing](https://elevenlabs.io/pricing) & [ElevenLabs Models](https://elevenlabs.io/docs/models) (Verified Sep 2026) |
| **Runway** | `Gen-3 Alpha Turbo` (AI Video Cutaways) | Developer API | • $0.01 per credit<br>• 5 credits/sec ($0.05 / sec)<br>• 5s clip = **$0.25** | Prepaid API Credit Purchase | **$10.00** minimum credit purchase (no recurring monthly fee) | [Runway Pricing](https://runwayml.com/pricing) (Verified Sep 2026) |
| **Pexels** | Video Search & Download (Stock B-Roll) | Developer API | Free (commercial use with photographer attribution) | Free API | **$0.00** | [Pexels API Guidelines](https://www.pexels.com/api/) (Verified Sep 2026) |
| **Pixabay** | Video Search & Download (Stock B-Roll) | Developer API | Free (commercial use under Pixabay Content License) | Free API | **$0.00** | [Pixabay API Docs](https://pixabay.com/api/docs/) (Verified Sep 2026) |

### 4.2 Account Ownership & Key Ingestion Protocol

*The pipeline owner manually creates and owns all provider accounts; the pipeline never attempts account or key creation.*

| Provider | Required Secret Env Variable | Required Account Tier | Pipeline Failure Mode if Key is Absent |
|---|---|---|---|
| **OpenAI** | `OPENAI_API_KEY` | Account with active billing and credit balance | Raises `PipelineFailure(FailureType.FATAL, "Missing secret: OPENAI_API_KEY")`. Spend ledger does not reserve funds; pipeline halts immediately. |
| **ElevenLabs** | `ELEVENLABS_API_KEY` | Starter Plan ($6/mo) or above with commercial rights | Raises `PipelineFailure(FailureType.FATAL, "Missing secret: ELEVENLABS_API_KEY")`. Pipeline halts immediately. |
| **Runway** | `RUNWAY_API_KEY` | Developer account with active API credit pack | Raises `PipelineFailure(FailureType.FATAL, "Missing secret: RUNWAY_API_KEY")`. Pipeline halts immediately. |
| **Pexels** | `PEXELS_API_KEY` | Free developer account | Raises `PipelineFailure(FailureType.FATAL, "Missing secret: PEXELS_API_KEY")`. Pipeline halts immediately. |
| **Pixabay** | `PIXABAY_API_KEY` | Free developer account | Raises `PipelineFailure(FailureType.FATAL, "Missing secret: PIXABAY_API_KEY")`. Pipeline halts immediately. |

### 4.3 Urdu Language, Model Selection & Timestamp Verification

- **Per-Model Language Verification**:
  - `eleven_multilingual_v2`: Supports 29 languages (Arabic, Bulgarian, Chinese, Croatian, Czech, Danish, Dutch, English, Filipino, Finnish, French, German, Greek, Hindi, Indonesian, Italian, Japanese, Korean, Malay, Polish, Portuguese, Romanian, Russian, Slovak, Spanish, Swedish, Tamil, Turkish, Ukrainian). **Urdu is NOT supported on `eleven_multilingual_v2`**.
  - `eleven_v3`: Supports 74+ languages and explicitly includes **Urdu (`ur`)**.
- **Model Selected**: The pipeline selects **`eleven_v3`** as its production voice model for Urdu synthesis.
- **Timestamp Availability**: The `POST /v1/text-to-speech/{voice_id}/with-timestamps` endpoint is Generally Available (GA) for `eleven_v3` and returns exact float arrays for `character_start_times_seconds` and `character_end_times_seconds`.
- **Urdu Whitespace Tokenization Warning**:
  - *Status*: `UNVERIFIED (Urdu whitespace tokenization)`.
  - While ElevenLabs returns character-level timestamps, grouping characters by whitespace into word spans for ASS karaoke subtitles is theoretically valid for Urdu script but remains unverified on live audio until a real generated sample is inspected.
  - **Explicit Check in Step 1**: Step 1 (Proof Run) includes a mandatory verification check asserting that generated Urdu word boundaries match actual speech phoneme intervals and remain legible in the 16:9 and 9:16 video renders.

