# Progress

Owner-facing log. Same file every time. Newest dated line first.
Statuses: **not started** / **in progress** / **in review** / **done**.
PR is `—` until a pull request exists.

**Updated:** 9 Dec 2026, Asia/Karachi.

## Changed

- **9 Dec 2026.** Fixed the two M1 gate failures in code: the length clamp now trims any script that lands over the tolerance band before Approval 1, and removed text is surfaced in the Approval 1 bundle. The clamp keeps whole sentences where it can and only cuts at a word when needed to stay above the minimum. Cost now comes from ledger minor units instead of a missing attribute; a settled zero stays zero, and Gemini records token usage as an estimate. Updated this page to the `M1-T*` IDs and the merged PRs #14–#16.
- **5 Dec 2026.** Added this file. Live `gpt-4o-mini` runs wrote news, explainer and marketing scripts (Urdu and English). None reached Approval 1: length or unsupported claims. Ads must not web-search; live search stored no confirmed dates.
- **4 Dec 2026.** Gemini wrote the English marketing script (hook + CTA labelled). Gemini search then 429. Ollama script call had already 402.
- **3 Dec 2026.** Product cut in use locally: three script styles (news, explainer, marketing), not sad / motivational / extra storytelling. Offline fake path reaches Approval 1 for those three.

## Need from you

- **Stock PRs #10–#12: which one to keep?** Keep `lab/pixabay-openai-vision`; it contains the same select-clip core as the other two plus the later 9:16 portrait and title-card fixes. Close the other two.
- **M1 live gate: approve three paid runs?** Yes, one per style on `gpt-4o`; it is the provider the latest live scripts used and costs cents per run. Without them the gate stays at 0/3.
- **Script styles: three or six?** Keep three (news, explainer, marketing); that is what the guides, example briefs and tests cover.
- **M1 risk report: in or out?** Leave it out for now; no current brief carries a sensitive-topic policy, so it would be an unused gate.

## Real runs

Text stages only. Cost is the ledger amount, marked estimate where the provider reports no billed amount. No finished minute, so cost/min is not a video cost. **Score is yours.**

| Job ID | Date (Asia/Karachi) | Style | Language | Cost | Result | Stop reason |
|---|---|---|---|---|---|---|
| `job_a2e9f703a44f` | 5 Dec 2026 | news, 90s | ur | ~9¢ estimate (`gpt-4o-mini`) | Script written | Evidence failed closed: hardship lines not in sources. |
| `job_81f1978b618c` | 5 Dec 2026 | explainer, 60s | ur | ~7¢ estimate + one web search (`gpt-4o-mini`) | Script written | Evidence failed closed: 11 claims not found in sources. |
| `job_d19f2bfc51f8` | 5 Dec 2026 | marketing, 45s | ur | ~6¢ estimate, no web search (`gpt-4o-mini`) | Script written; evidence passed | Length repair 52.1s vs max 51.7s. |
| `job_4cd031be94bb` | 5 Dec 2026 | explainer, 90s | en | ~4¢ estimate + search (`gpt-4o-mini`) | Script written | Length 106.7s vs max 103.5s. |
| `job_26b93a039a65` | 4–5 Dec 2026 | marketing, 45s | en | Gemini estimate unpriced ($0 recorded), then OpenAI text | Gemini script had hook + CTA; OpenAI rewrite written | Evidence failed closed: name + CTA URL. |

Offline fixture rehearsal on 9 Dec (not live, no cost): `job_cc3f5cd3bb57` reached Approval 2; five other fixture jobs failed their fixture checks. Not a scored video.

## M1 — Brief, research, script

Gate: one live brief per working style through Approval 1, tone and length matching. **0 / 3** live; the five live runs above stopped before Approval 1.

| ID | Task | Status | PR |
|---|---|---|---|
| M1-T1 | Brief validation before any paid call: topic, language, format, length, style, presenter, audience / CTA / mood by style | done | [#14](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/14) |
| M1-T2 | Script styles: news, explainer, marketing (Urdu + English guides, hook in 5s, beats, ending/CTA) | done | [#14](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/14) |
| M1-T3 | Bilingual research: provider choice, ur+en queries, region, recent, confirmed dates | done | [#14](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/14) |
| M1-T4 | Live runs pause at Approval 1: length band, evidence repair, approval bundle | done | [#15](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/15) |
| M1-T5 | Keep news and explainer scripts inside the sources | done | [#16](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/16) |
| M1-T6 | Extra presets: sad, motivational, storytelling | not started | — (cut unless you put them back) |
| M1-T7 | Two independent sources per factual claim; trusted/blocked lists | in progress | — (domain cap 2; no trusted-list product) |
| M1-T8 | News fully sourced; marketing uses offer facts only (no web search) | in progress | — (first research is local for ads; a later repair still searched until we stop that) |
| M1-T9 | Research saved with links and excerpts | done | — |
| M1-T10 | Claim-to-source map; single-source and undated flagged | done | — (offline; live maps are what stopped the jobs) |
| M1-T11 | Risk report for sensitive topics | not started | — |
| M1-T12 | Script follows style: hook, beats, ending/CTA | in progress | — (Gemini marketing labelled hook+CTA; OpenAI often left `kind` blank or `narration`) |
| M1-T13 | Character-budget length (Urdu ~16 cps; English separate) | done | — (check works; live repairs overshot until the 9 Dec clamp) |
| M1-T14 | English scripts as well as Urdu | done | — |
| M1-T15 | Auto rewrite until review scores pass | not started | — |

## Blockers

- GitHub access is blocked here: `git fetch` fails with `Permission denied (publickey)` and `gh` is not logged in. This branch cannot be pushed or opened as a PR until the SSH key is fixed.
- PR #8/#9 review fixes cannot start without the review text or working GitHub access.
- Live Job IDs cannot be produced until the three paid runs are approved.

## M2 — Footage and visuals (was 4 Dec)

| ID | Task | Status | PR |
|---|---|---|---|
| M2-01 | Visual for every sentence; no repeated shot | in progress | — |
| M2-02 | Query ladder + English translation of Urdu | in progress | — |
| M2-03 | `select_clip`: 1080p, duration, orientation, vision | in review | GitHub #10–#12 (one branch to keep: `lab/pixabay-openai-vision`) |
| M2-04 | Exclude words, 24h cache, no clip reuse | done | — |
| M2-05 | Representational stock for conflict news | done | — |
| M2-06 | Owner media import + rights + pin | done | — |
| M2-07 | Fallback cards (number/title first); lower-thirds if they already render | not started | — |
| M2-08 | Second stock library; brand kit | not started | — |
| M2-09 | AI image/video lane | not started | — (default: leave out) |

## M3 — Voice and presenter (was 8 Dec)

| ID | Task | Status | PR |
|---|---|---|---|
| M3-01 | Urdu and English voices actually used | not started | — |
| M3-02 | Word timings, loudness, supplied narration | done | — |
| M3-03 | Footage presenter native 16:9 and 9:16; split ≤45s; resume without double pay | in progress | — |
| M3-04 | Long narration batch join | in progress | — |
| M3-05 | Photo presenter (LivePortrait) on the main path | not started | — (blocked on quality) |
| M3-06 | Pronunciation list; face-detector replacement; auto lip-sync QC; $1 / $0.60 checkbox | not started | — |

## M4 — Edit, QC, approval 2 (was 10 Dec)

| ID | Task | Status | PR |
|---|---|---|---|
| M4-01 | Technical QC, policy QC, word-timed Urdu captions | done | — |
| M4-02 | Burned-in captions + SRT; pixel check for clipped captions | in progress | — |
| M4-03 | Style cadence; 9:16 reframe stock only | not started | — |
| M4-04 | Approval 2 (owner watches); `--retry-edit` | done | — (drop “time spent”) |
| M4-05 | Cost vs real usage; latest status after resume | not started | — |
| M4-06 | Licensed music/SFX catalogues, animatic, OTIO, −0.5 dBTP retune | not started | — |

## M5 — Publish and proof (was 14 Dec)

| ID | Task | Status | PR |
|---|---|---|---|
| M5-01 | Title, description, tags for the video you actually made | not started | — |
| M5-02 | Private YouTube upload (308 without Range, token refresh) | not started | — |
| M5-03 | YouTube synthetic label if presenter or TTS | not started | — |
| M5-04 | Owner-scored news or explainer ≥8, plus 16:9 or 9:16 as asked | not started | — |
| M5-05 | Five-style launch pack, server/queue/GUI, HF org, consent register | not started | — (later / cut) |
