# Progress

Owner-facing log. Same file every time. Newest dated line first.
Statuses: **not started** / **in progress** / **in review** / **done**.
PR is `—` until a pull request exists.

**Updated:** 11 Dec 2026, Asia/Karachi.

Status **done** means the offline check passes. **Passes live** is a separate column.
A style is live only after three different topics reach Approval 1. That column is
still no. No credit run was started for this change. Approval 1 was not granted.

## Changed

- **11 Dec 2026.** A number card follows the brief canvas: 9:16 is 1080x1920. An English figure is Noto Sans. A Urdu figure stays Nastaliq. No paid call was made. Approval 1 and Approval 2 were not granted.
- **11 Dec 2026.** `vp resume --retry-edit` keeps the Pixabay clip ids from the preview out of the next stock search, including when the search result is still cached. No paid call was made. Approval 1 and Approval 2 were not granted.
- **11 Dec 2026.** An English caption uses bundled Noto Sans, and a Nastaliq size of 160 or 220 is capped at 64. Urdu captions keep the style-profile face and size. One FFmpeg frame was rendered offline. No paid call was made. Approval 1 and Approval 2 were not granted.
- **11 Dec 2026.** ElevenLabs narration requests `output_format=wav_24000`. The saved file is WAV when the bytes are WAV or raw PCM, and MP3 only when the bytes are MP3. No paid call was made. Approval 1 and Approval 2 were not granted.
- **11 Dec 2026.** After Approval 1, stock vision follows `VP_M1_PROVIDER` (OpenAI on the OpenAI profile; Ollama stays the default). An English script is budgeted at 16 characters per second so the spoken-duration check is not applied to a script written at the Urdu rate. Approval 1 shows ledger settled or reserved cents. No paid run was executed. Approval 1 and Approval 2 were not granted.
- **11 Dec 2026.** A one-prompt sentence can name `news`, `explainer`, or `marketing` before `|`. Those words set `script_style` and show on the brief screen. A style word after `|` stays part of the topic. Two style words before `|` start no job. No paid run was executed. Approval 1 and Approval 2 were not granted.
- **11 Dec 2026.** News and explainer now stop before the script when the saved sources are not two independent, dated sources (`not enough sourced material`). The script is written from those claim ids and aimed at 90 percent of the existing character cap, with one shorten if it is still over. A text stage that exceeds its limit fails instead of starting the next paid stage. Marketing evidence review does not search the web. Spend is recorded per stage, including a stage that then failed, and shown when a session stops. Live Approval 1 is still 0/3. The command to run, in your terminal, is `uv run python scripts/vp_once.py --cap 1.00 "english news | <well-sourced topic>"`. Stop at Approval 1. No paid run was executed. Approval 1 and Approval 2 were not granted.
- **10 Dec 2026.** `job_26b93a039a65` Gemini cost corrected from the local ledger. Eight calls on `gemini-3.5-flash-lite` are settled at 0¢ with evidence "no billed amount; not a settled invoice". That 0 is not Google's bill. The script ran, evidence succeeded after HTTP 503, and the claim-check search did not finish (HTTP 429, four tries). No new paid run was executed.
- **10 Dec 2026.** Credit recording on `feat/one-prompt-session`: avatar is planned only for presenter `photo` or `footage`, and `presenter: off` stays on the brief. A paid call refuses a spend file with no `expires_at`. OpenAI and Gemini reserves include the output cap and web search, and the ledger evidence records token, search, and ElevenLabs character credits. A job's committed spend includes earlier days. No credit-costing run was executed. Approval 1 and Approval 2 were not granted.
- **10 Dec 2026.** One-prompt follow-up on `feat/one-prompt-session`: an unrecognized lead says to put the topic after `|`. A warning on screen needs the word `yes`. `session.jsonl` is mode 0600. A planned visual source outside the allowed list fails the stage. Approval 1 prints the hook and flagged claims. The next `vp` command stops when under 20 minutes of spend authorization remain. `--seen-hash` is documented as a drift check. No paid run. Approval 1 and Approval 2 were not granted.
- **10 Dec 2026.** One-prompt session on `feat/one-prompt-session`: scripted answers cannot start the real `vp` command. Spend is authorized only by typing the cap as `$2.00`. Approval 2 shows the proxy, QC counts, clip licence, and bundle hash, and `vp approve` records the decision only when that hash still matches the checkpoint. Offline suite passed. No paid run. Approval 1 and Approval 2 were not granted.
- **5 Dec 2026.** Added this file. Brief/research/script path exists on `lab/m1-brief-research-script` (not pushed). Live `gpt-4o-mini` runs wrote news, explainer and marketing scripts (Urdu and English). None reached Approval 1: length or unsupported claims. Ads must not web-search; live search stored no confirmed dates.
- **4 Dec 2026.** Gemini ran on `job_26b93a039a65` (`gemini-3.5-flash-lite`, Asia/Karachi). The script call wrote a hook-through-CTA script (20:26). Evidence review returned HTTP 503, then succeeded on retry (20:27). The claim-check search did not finish: HTTP 429 `RESOURCE_EXHAUSTED` at 20:27, 20:30, 20:37, and 21:17. The ledger settled all 8 Gemini calls at 0¢ because the response has no billed amount. That is not an invoice. Ollama's earlier script call had already returned HTTP 402.
- **3 Dec 2026.** Product cut in use locally: three script styles (news, explainer, marketing), not sad / motivational / extra storytelling. Offline fake path reaches Approval 1 for those three.

## Need from you

- Run one well-sourced English news or explainer topic yourself and stop at Approval 1: `uv run python scripts/vp_once.py --cap 1.00 "english news | <well-sourced topic>"`. A style counts as live only after three different topics. This work did not start that run.
- Confirm script styles: three (news, explainer, marketing) vs the original six (also sad, motivational, storytelling). Local work used three.
- Score the live scripts below, or say to fix length + evidence first and re-run. Do not resume the failed jobs unless you want to pay for another rewrite.
- Approval 1 is yours; it was not granted on any job.
- Still open from the original plan: presenter footage/photos + consent; second stock library; music/SFX library; map cards vs skip; AI images in or out; face-detector replace vs buy; owner screen vs CLI; YouTube default privacy.

## Real runs

Text stages only. No finished minute, so **cost/min** is not a video cost. **Score** is yours.

| Job | Date (Asia/Karachi) | Style | Format | Cost / min | Score | Outcome |
|---|---|---|---|---|---|---|
| `job_a2e9f703a44f` | 5 Dec 2026 | news, ur, 90s | 16:9 | — (text; ~9¢ ledger on `gpt-4o-mini`) | — | Script written. Evidence failed closed (hardship lines not in sources). |
| `job_81f1978b618c` | 5 Dec 2026 | explainer, ur, 60s | 16:9 | — (text; ~7¢ + one web search) | — | Urdu script written (wind, not moon). Evidence failed closed (11 claims). |
| `job_d19f2bfc51f8` | 5 Dec 2026 | marketing, ur, 45s | 16:9 | — (text; ~6¢, no web search) | — | Urdu script written. Evidence passed. Length repair 52.1s vs max 51.7s. |
| `job_4cd031be94bb` | 5 Dec 2026 | explainer, en, 90s | 16:9 | — (text; ~4¢ + search) | — | Script written. Length 106.7s vs max 103.5s. |
| `job_26b93a039a65` | 4–5 Dec 2026 | marketing, en, 45s | 16:9 | — (8 Gemini calls recorded at 0¢, not an invoice; then OpenAI text) | — | Gemini script ran (hook+CTA). Evidence succeeded after HTTP 503. Search did not finish: HTTP 429, four tries. OpenAI rewrite then evidence failed (name + CTA URL). |

Offline fake: `tests/test_m1_offline_approval1.py` reaches Approval 1 for the three example briefs. Not a scored video.

## M1 — Brief, research, script (was 2 Dec)

Gate: one live brief per **working** style through Approval 1, tone and length matching. **0 / 3** live.

| ID | Task | Status | Passes live | PR |
|---|---|---|---|---|
| M1-01 | Brief: topic, language, format, length, style, presenter on/off (audience / CTA / mood only if the style needs them) | in progress | no | — `lab/m1-brief-research-script` |
| M1-02 | Style presets: news, explainer, marketing (Urdu + English guides, hook in 5s, beats, ending/CTA) | in progress | no | — |
| M1-03 | Extra presets: sad, motivational, storytelling | not started | no | — (cut unless you put them back) |
| M1-04 | Brief check before any paid call | done | no | — (offline tests; live jobs use it) |
| M1-05 | Research: several queries, ur+en, region, recent, confirmed dates | in progress | no | — (queries exist; live search stored 0 confirmed dates) |
| M1-06 | Two independent sources per factual claim; trusted/blocked lists | in progress | no | — (domain cap 2; same wire body counts as one; no trusted-list product) |
| M1-07 | News fully sourced; marketing uses offer facts only (no web search) | in progress | no | — (script is blocked when sources are thin; marketing evidence does not search) |
| M1-08 | Research saved with links and excerpts | done | no | — |
| M1-09 | Claim-to-source map; single-source and undated flagged | done | no | — (offline; the script is now written from claim ids) |
| M1-10 | Risk report for sensitive topics | not started | no | — |
| M1-11 | Script follows style: hook, beats, ending/CTA | in progress | no | — (Gemini marketing labelled hook+CTA; OpenAI often left `kind` blank or `narration`) |
| M1-12 | Character-budget length (Urdu ~16 cps; English separate) | done | no | — (offline check passes; the first draft aims at 90 percent of that cap; not yet live) |
| M1-13 | English scripts as well as Urdu | done | no | — (offline; not yet live) |
| M1-14 | Auto rewrite until review scores pass | not started | no | — (one evidence repair and one shorten stay; no score chasing) |
| M1-15 | Approval 1: owner reads script and sources | in progress | no | — (pause exists; no live job is waiting; 0/3 styles) |

## M2 — Footage and visuals (was 4 Dec)

| ID | Task | Status | PR |
|---|---|---|---|
| M2-01 | Visual for every sentence; no repeated shot | in progress | — |
| M2-02 | Query ladder + English translation of Urdu | in progress | — |
| M2-03 | `select_clip`: 1080p, duration, orientation, vision | in review | GitHub #10–#12 (vision / Gemini / clip select — confirm merge) |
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
