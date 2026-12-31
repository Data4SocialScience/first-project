# Commercial readiness scorecard

The goal is an **automated system that produces monetisable YouTube videos at a steady volume**, not a supervised MVP.

- Score each area at every milestone review, and whenever the developer claims the system is production-grade.
- Statuses: **NOT STARTED**, **PARTIAL**, **MET** or **BLOCKER**.
- Evidence is required for MET.
- Don't block ordinary PRs on this; flag regressions.

Policy and pricing facts change. **Check the current official source and cite it with a date** before marking anything MET.

## 1. Rights and licences (can every output be sold or monetised?)

| Item | Pass criterion |
|---|---|
| Model licences | Each model used in production (Gemma, LatentSync and its face-detection dependency, any TTS) is cleared for commercial use, with the licence quoted. **Known blocker in the avatar route:** InsightFace `buffalo_l` is non-commercial. |
| Provider terms | ElevenLabs plan allows commercial use; Ollama Cloud terms allow commercial use at the planned volume; Pixabay Content License followed (no standalone redistribution, no misleading use of people, brands or trademarks). |
| Per-video licence record | Every output has a machine-readable list of each asset, its source, licence and URL, kept with the video. |
| Presenter and voice consent | Signed consent for every presenter's likeness and voice, covering commercial use, AI processing and distribution. Missing consent blocks the render. |
| Fonts and music | OFL fonts with licence files; music only from cleared sources, with records. |

## 2. Platform and monetisation compliance

| Item | Pass criterion |
|---|---|
| AI and synthetic disclosure | The upload sets YouTube's altered or synthetic content disclosure whenever avatar or AI media is used. |
| Automated-content policies | Reviewed against YouTube's current monetisation policies on repetitive, mass-produced or inauthentic content. Each video has genuine editorial value (original script, sourcing, commentary) and is not templated filler. Record the review and its date. |
| Copyright-claim risk | A process for handling YouTube copyright (Content ID) claims against stock or audio, and a record of the claims received. |
| News and legal risk | Fact-checking stays mandatory. Corrections and takedown process are defined. Defamation-sensitive claims (named people or companies) are flagged for human review. |
| Upload readiness | The YouTube uploader is proven on a real private upload. OAuth app status and the daily upload quota are checked against the planned volume. |

## 3. Automation and throughput

| Item | Pass criterion |
|---|---|
| Unattended operation | A scheduled or queued job goes from topic to the approval-1 stop with no manual steps. Failures are visible and alerted, never silent. |
| Human time per video | Measured minutes the owner spends at the gates. Target agreed with the owner, for example ≤ 10 minutes per video. The review interface makes approving fast. |
| Throughput | Videos per day achieved against `targets.yaml` (`daily_long_form_jobs`, `daily_shorts_jobs`), with renders and GPU jobs running concurrently within limits. |
| Success rate | At least 90% of jobs reach a deliverable without engineering intervention, over at least 20 consecutive real jobs. Failure causes are categorised. |
| Recovery | Resume after a crash or reboot without double spending. Proven by a real interrupted run. |

## 4. Unit economics

| Item | Pass criterion |
|---|---|
| All-in cost per video | Cost per finished video and per finished minute, including LLM, TTS, stock, GPU, compute, storage and plans. Reconciled against provider invoices monthly, not the ledger estimate alone. |
| Free-tier dependencies | No production dependency on a free or "included usage" tier without a paid fallback and a known price. Ollama Cloud and any Hugging Face free paths are identified. |
| Budget controls | Daily and monthly spend caps and a kill switch are enforced, and alerts fire before a cap is reached. |
| Margin | Cost per video against the expected revenue per video (the owner's estimate). Recorded. |

## 5. Deployment and operations

| Item | Pass criterion |
|---|---|
| Runs off the laptop | A reproducible deployment (for example a container or server, documented) with no dependence on the owner's PC, paths or sleep settings. |
| Secrets | Production keys live in a managed secret store with rotation, not user environment variables. Least-privilege keys (for example ElevenLabs scopes). |
| Observability | Logs, metrics (jobs, failures, spend, durations) and alerts, plus a simple dashboard. |
| Backups and retention | Database and approved outputs are backed up. Retention rules are applied (`targets.yaml` retention values). |
| Environments | Separate test and production configuration. CI green on every merge, including lint (the baseline must be cleaned first). |
| Versioning | Tagged releases with change notes. The engine version is pinned and its upgrades reviewed. |

## 6. Quality at scale

| Item | Pass criterion |
|---|---|
| Consistent quality | The owner's score is ≥ 8/10 on a sample of real videos across at least 3 topics, and **stays there across consecutive weeks**, not just on one showcase video. |
| Language coverage | Urdu and English both proven by real runs. |
| Brand consistency | Intro/outro, captions, look and voice are consistent across videos, through style profiles. |

## 7. Maintainability and handover risk

| Item | Pass criterion |
|---|---|
| Documentation | A new engineer can set up, run, debug and deploy from the docs alone. Test this by asking a fresh session to do it. |
| Bus factor | No critical knowledge that exists only in one person's head or machine. |
| Code health | Lint baseline cleared; no dead fixture paths in production profiles; dependencies pinned and updated. |

## Reporting

Write a scorecard to `reviews/YYYY-MM-DD_COMMERCIAL.md`:

- each item's status and evidence;
- the top 3 commercial blockers;
- what would move the system from MVP to the first paying-channel launch.

**The developer's "production-grade" claim is only VERIFIED when sections 1–5 are all MET.**
