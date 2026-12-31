# Engineering review: content engine + avatar engine, 24 Dec 2026

**What was reviewed:** pipeline `origin/main` `2c726d5` (it contains `9752868`); avatar engine `origin/main` `d00c600`. Open PRs, listed but not scored: pipeline #8, #9, #10, #11, #12, #17, #24; engine: none. **Labels:** **V** = VERIFIED (I saw the proof), **C** = CLAIMED (only the developer says so), **NF** = NOT FOUND.

## 1. Verdict
**Score: 56 / 100** (likely range 50–60). **Ladder: step 3, "First full video".** It is not yet step 4.
1. The pipeline really does turn one sentence into a finished English video with real AI, voice and stock. This happened 5 times on 3 topics, but only 5 of 42 live jobs since 12 Dec produced a video, and 4 of those 5 needed the developer to stop, fix code and resume (V).
2. No video is publishable today. Every one has footage that does not match the words, and none has music (V). Urdu, 9:16 and the AI presenter have never appeared in a finished video (V).
3. The owner's two gates are not really the owner's. The approver is a free-text name that defaults to `owner`. Every December approval was the developer's (owner confirmed). And a paid call can be sent twice after a crash (V, reproduced).

## 2. Score table
| Area | Points | Owner accepted? | Proof | What is missing |
|---|---|---|---|---|
| Brief, research, script | 9.4 / 15 (EN 75%, UR 50%) | No | English scripts passed Approval 1 on news, explainer and marketing topics (`job_63c5f1f302d7`, `job_1a64b1156a4e`, `job_13cd3534832d`). Evidence check fails closed (V). | Urdu: 2 of 3 live scripts were rejected; the third (`job_3248d84e7b9c`) is C. Many runs stop on length and name-guard rules. |
| Footage and visuals | 11.25 / 15 (75%) | No | 5 real videos, 3 topics (V) | Wrong clips in every video. Only 16:9 proven; 9:16 is code and tests only. |
| Voice | 6.25 / 10 (EN 75%, UR 50%) | No | ElevenLabs narration in 5 English videos (V, not heard) | The Urdu speaking-rate fix is not on main (V). Urdu voice exists only in clip 6. |
| AI presenter (capped at 50%) | 7.5 / 15 | No | Engine: portrait, Linux, intake and photo work, +1,188 lines (V). Pipeline adapters `src/vp/adapters/lipsync_*.py` and offline tests. Clip 6 (V). | No finished video with a presenter. 3 fixes are lost. Quality is poor. |
| Edit, captions, music, QC | 8.4 / 15 | No | Cuts, word-highlight captions and QC passed in 5 real runs (V) | No music at all (`fake_music` is disabled in the live profile). Text cards are used as filler. Urdu captions are unproven. |
| Publishing to YouTube | 5 / 10 (50%) | — | Private-only uploader, 11 tests pass (V) | Not wired into any profile (all use `dry_run_publisher`). Never uploaded. |
| Running it for real | 3.5 / 10 | — | CI workflow exists but never ran on December code. Temporal queue code is unused (Sep). Logs exist. The owner screen is the terminal gate view, used in real runs. | No server, no live queue, no monitoring, CI red because of billing. |
| Licences, consent, legal | 5 / 10 (50%) | — | CC0/PDM filter `openverse.py:152`. Consent/licence block in policy QC `render_adapters.py:801-820` (V). | A brand name is visible in a video (v5 at 18 s). Consent and retention are undecided. No legal review. |
| **Total** | **56.3 → 56** | **No run has the owner's approval on record** | | |

## 3. Videos (watched as frames every 2 s plus cuts; audio not heard)
| # | Job | Score /10 | Worst problems | Publish? |
|---|---|---|---|---|
| 1 | `62e9f2b30037` coffee before | 3 | 0–15 s and 24–37 s almost all coffee beans; 22 s kettle on a campfire for "water temperature"; 15–21 s frozen still | No |
| 2 | `da6671ebd847` coffee after | 5 | 18.6–23.5 s natural hot spring for "93 °C water"; 33.6–38.3 s green hops in a factory; 38.3–40.7 s ends on a text card "enjoyed coffee" | No (closest) |
| 3 | `1cda155ea853` herbs before | 3 | 14.2–19.4 s three text cards in a row; 4–7 s a boy harvesting taro; 8–9 s plating food for "sunny windowsill" | No |
| 4 | `17dc9cdef434` herbs after | 4 | 11–15 s cactus for "basil and mint"; 19–21 s snowy forest for "six hours of sun"; 34.5–39 s the same lavender field for 5 s | No |
| 5 | `13cd3534832d` walking | 5 | 18–19 s branded boxing glove ("SKO SPORTKO") for "natural light"; 12–15 s skateboarding, not walking; 24–25 s lip close-up | No |
| 6 | `3248d84e7b9c` Urdu presenter | 3 | 10.0–10.4 s segment join shows a ghosted double face, then the framing jumps; mouth blurred with no teeth detail (18–19.5 s); dim webcam source, landscape, no stock or captions, peak +0.1 dBFS | No |

The technical side is fine: 1920×1080, 30 fps, −14.2 to −15.3 LUFS, true peak −2.9 dBFS, no silence. Captions are about 3% of frame height, which is small on a phone. **The set proves:** English, 16:9, about 40 s marketing videos on 3 topics. **It does not prove:** Urdu, 9:16, news or explainer, anything over 43 s, music, a presenter inside a video, or an upload. The older clips are 6 test patterns (offline) plus 2 early stock clips (5 Dec and 9 Dec); the 9 Dec one is logged "live" at $0 (C).

## 4. What really works today / claimed but not proven
**Works (V):**
- one-sentence driver with a typed spend cap, which refuses piped answers and `--auto-approve` (`session_driver.py:305`, `:921`)
- network deny by default (`http.py:145`, `:632`)
- run-approval file, budget cap, kill switch (`http.py:674-984`)
- hash-bound approvals (`approvals.py:21-30`, `:99-114`)
- private-only uploader (`youtube.py:308`)
- source check that fails closed (many real stops)
- 5 real English videos
- safety tests: 16 files, 141 tests; 140 passed, and `test_item1_gate` failed under 4-way load but passed alone (shared job file; test setup)
- coordinator's full run: 146 files pass (C to me)

**Claimed, not proven:**
- "31 finished videos": really 24 offline (18 deleted, 6 test patterns) + 7 live, of which 5 are real paid videos (V count)
- $11.37 total: the sheet adds up, but there are no invoices (C)
- cost per finished minute: 49–51¢ by ledger per video (C), but **$2.70/min all-in** since 12 Dec ($9.16 for 3.39 min), or $1.98 without the presenter work (V arithmetic)
- presenter cost: $1.86 for 28.6 s = **$3.90 per presenter-minute**, against the $1.00 target. The 925 GPU seconds are **NF** in `docs/HF_GPU_JOB_LOG.md`, which ends on 27 Nov
- the three 17 Dec presenter fixes (Urdu speaking rate, portrait cuts, zero-length captions): **NF on main** (V; the last code commit is 17 Dec stock/script work)
- the work log says "Approval 2 granted by the owner" for coffee: false (owner confirmed)

## 5. Top 5 problems
1. **Owner gates can be passed by anyone (V).**
   - `vp approve --by` is free text with the default `owner` (`cli.py:1034`).
   - The prompt can set "approver <name>" (`session_driver.py:538-541`), and "owner" is not refused (`:33-35`).
   - `vp resume --auto-approve` works on real jobs (`cli.py:1181`, `pipeline.py:1326`, `:2707`), against ACCEPTANCE A3.
   - The run-approval file is plain JSON that anyone can write.
   - Fix: approvals tied to the owner (a signed file or owner login), no default name, auto-approve only in tests. **Medium.**
2. **Footage does not match the words, so nothing is publishable.** Fix: reject clips that contradict the line (snow vs sun, cactus vs basil), raise the vision pass mark from 7, add a paid stock library. **Large.**
3. **Double payment on resume (V, reproduced).** A paid call left `SUBMITTED` by a crash is re-sent in a new process, because the guard checks only an in-memory set (`http.py:951-962`). This code predates December. Fix: treat a stored `SUBMITTED` like `UNKNOWN` and add a test. **Small.**
4. **Urdu and the presenter are unproven end to end, and the 3 fixes are lost.** Fix: rebuild them with tests, then make one finished 9:16 Urdu video with a presenter scene. **Large.**
5. **Reliability is low and the code is fragile.**
   - 12% of live jobs finish.
   - Fixes are general in kind (no coffee or herb rules found), but the name guard is a growing list of about 200 words (`ollama.py:860-1065`, used at `:1104-1112`).
   - The files are very large: `ollama.py` (4,195 lines; really the OpenAI text backend), `pipeline.py` (3,422) and `cli.py` (2,151).
   - Shared state: `_SUBMITTED_CALLS` (`http.py:61`) and `.vp_jobs.json`.

   Fix: split the files, replace word lists with checks against the sources, one job store per job. **Medium.**

## 6. Next 5 steps to reach step 4 (repeatable videos)
1. Fix problems 1 and 3 (owner-only approvals, the repeat-payment guard).
2. The owner fixes Actions billing; get main green on CI, including lint and types.
3. Rebuild the 3 presenter fixes with tests; make a finished Urdu 9:16 video with a presenter.
4. Footage relevance work (problem 2), tested on 5 new topics.
5. Run 3 consecutive real runs on at least 2 new topics per language, with no code change between them. The owner approves both gates and records a score.

## 7. Decisions the owner must make
- Who may approve: owner only, or a written delegation to the developer for test runs.
- Footage source: stock-only, AI images, or a paid stock library (Pexels keys are paused).
- A licensed music source.
- Presenter: studio-quality source footage, and whether the presenter is in scope for launch.
- Which language and format to launch first.
- Fix GitHub Actions billing.
- Retention and consent, from the legal register.

**Please listen** (I cannot hear audio):
- v2 0–5 s, 16–24 s ("93 degrees Celsius"), 38–41 s
- v5 0–10 s, 30–40 s
- v1 15–22 s (level change)
- v4 at the cuts 5.1, 8.7, 11.3 s
- v6 the whole clip: Urdu pronunciation and speed, lip timing at 9–11 s and 21 s, possible clipping (peak +0.1 dBFS)

## 8. What I could not check
- **Audio:** voice quality, music and lip timing. I can't hear audio, and there is no local speech-to-text.
- **Provider invoices and dashboards:** so spend stays CLAIMED.
- **The runs folders and job databases:** they are on the developer's PC, so approval rows are CLAIMED.
- **The deleted November videos.**
- **Real YouTube upload, server and CI behaviour:** none exist or ran.
- **Urdu caption accuracy.**
- **The full test suite:** I ran only the safety subset, as agreed.
