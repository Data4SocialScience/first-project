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
