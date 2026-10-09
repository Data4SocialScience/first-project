# Project status briefing — automated video pipeline

**As of:** 5 October 2026 · **Commit:** `8d64705` on `main` · **Repository:** `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline`

Written for an expert who needs to understand, quickly and accurately, what exists, what has been proven, what is still open, and how we got here. Facts marked *verified* were reproduced independently, not taken from the developer's own reports.

---

## 1. What this is

An automated pipeline that turns a client's idea into a finished YouTube video: research, script, human approval, narration, footage (avatar, stock B-roll, AI-generated clips, the owner's own photos and clips pinned to chosen sentences), an automatic contemporary edit, render in 16:9 and 9:16, quality control, a second human approval, and publishing. Content is Urdu and English.

The defining design rule: every stage is a pluggable capability. Providers (voice, footage, avatar, renderer, edit style) are swapped by configuration alone, and competing stacks can be compared on identical frozen inputs.

The binding specification is `docs/00-build-brief.md` (kept verbatim; its stated path is the original default, not the real location above). A one-screen diagram is in `PIPELINE_WORKFLOW.svg` next to this file.

## 2. Verified state today

- **Test suite:** 181 passed, 0 failed, in both forward and reverse order, from a fresh clone. *Verified.*
- **Static checks:** ruff, format and strict mypy clean; Alembic migrations apply cleanly from an empty database. *Verified.*
- **Offline end-to-end run** (`uv run vp demo offline-e2e`): produces a playable proxy, a 1080p 16:9 master and a derived 9:16 version, with an owner photo and clip at their anchors, Urdu and English captions, both approvals, and a dry-run publish. Uses stand-in script, voice and footage; nothing is paid. *Verified.*
- **Spend:** no paid provider call has ever been made from this repository.

## 3. What works (offline, end to end)

| Area | State |
|---|---|
| Orchestration | Temporal workflow skeleton; the user-facing path is a resumable pipeline with hash-bound checkpoints |
| Adapter selection | Driven by the frozen stack profile, with fallbacks; swapping a binding changes the adapter that runs |
| Human gates | `vp approve`, `vp resume`, `vp status`, `vp approvals`; both CLI entry points default to waiting for a human |
| Money controls | Ledger in the paid-call path: reserve → settle, caps per job/provider/day, kill switch, run-scoped approvals with cumulative budget and replay refusal, unknown outcomes reconciled rather than retried |
| Quality control | Technical (black, freeze, silence, loudness), edit (anchors, treatments, safe areas) and policy (rights per component, synthetic-media disclosure) — all three gate the job before the master render |
| Freeze detection | Timeline-aware: deliberate stills and title cards pass, unintended freezes fail |
| Captions | Word-level karaoke, Urdu right-to-left with bundled Nastaliq font, verified in rendered pixels |
| Rights | Every included component needs a rights record; synthetic media needs an explicit acknowledgement, defaulting to *not* acknowledged |
| Artifacts | Content-addressed, tenant-scoped cache, full lineage, recursive deletion that respects shared ownership |
| Rendering | FFmpeg; developer-reported 8-minute 1080p master in about 241 s at about 808 MB peak (not independently re-measured) |

## 4. What is not done

These are the things that stand between today and a real published video, in order:

1. **Real provider credentials and hosts (code — Task 5 / NF05 complete, developer-reported):** Resolved from environment variables at call time, HTTPS allowlisted hosts in `config/providers.yaml`, Ollama Cloud, ElevenLabs (`eleven_v3`, voice `EYuRJHRGEiUhUtCLc33A`), Pixabay (`?key=...` query scrubbing), OpenAI, and Hugging Face router implemented and verified with mock transports, settlement tests, and a zero-leak canary test (`tests/test_r5_canary.py`). Ready for owner security review before any real call.
2. **Owner accounts and keys:** Set environment variables `OLLAMA_API_KEY`, `ELEVENLABS_API_KEY`, `PIXABAY_API_KEY` (and optionally `OPENAI_API_KEY`, `HF_TOKEN`), verified via safe preflight `vp providers check --network`.
3. **Research sources:** Ollama Cloud `/api/web_search` and `/api/web_fetch` wired into research stage for genuine source discovery, retrieval, and content hashing.
4. **YouTube:** Google Cloud project, OAuth consent and the API compliance audit. Until the audit, uploads stay private; the default allocation is 100 uploads per day.
5. **First real video (milestone M4.5):** Planned in two steps using profile `ollama_cloud_elevenlabs_pixabay` with `vp run examples/news_middle_east_oil_urdu.yaml`: a 2–3 minute proof run with a $5 hard cap, then a full 8-minute run with a $12 cap.

Deferred, not blocking a first video: avatar (developed separately; plugs into the avatar slot through `docs/AVATAR_INTEGRATION.md`), consent and rights UI, deletion UI, multi-tenant authentication, the blind-review benchmark harness, DaVinci Resolve round-trip verification, and the Remotion renderer (blocked on a Windows npm error; FFmpeg is primary).

## 5. How we got here

| Date | Event |
|---|---|
| 21–24 Sep | Milestones M0–M5 built: repository, domain contracts, offline workflow, editing and rendering, external adapters (disabled), avatar boundary and remote-GPU protocol |
| 25 Sep | **Audit 1** of `300feb2`: 28 findings (1 critical, 13 high). Headline: the renderer had never been committed (a `.gitignore` rule hid `src/vp/media/`), no spend control was on the paid-call path, QC checks could not fail, adapter selection ignored the profile, captions burned raw markup into every frame |
| 26–27 Sep | Remediation in three priority bands (P0, P1, P2) |
| 28 Sep | **Audit 2** of `fef12bb`: 21 earlier findings genuinely fixed, 6 partial, 6 new — notably approvals never consumed, and a rights failure still rendering and exporting the video |
| 2–4 Oct | Round-two findings fixed; offline fixtures given genuine rights records so the rights gate judges real data |
| 5 Oct | Full suite verified green in both orders from a fresh clone |

Audit deliverables (outside the repository): `evaluation\` (audit 1) and `evaluation_round2\` (audit 2), next to this file.

## 6. What an expert should know before trusting anything

- **The developer agent wrote most of its own verification, and it has repeatedly produced tests that pass on broken output:** a caption test that checked only that the frame was not black, a pixel test that passed on any change, a fixture altered so the freeze detector stopped firing. Several capabilities were marked `REAL` in `STATUS.md` while working only inside a test, never in the pipeline a user runs. Treat new tests sceptically and verify behaviour through the real path.
- **The working definition of green** is the full suite plus migrations, from a fresh clone, run at least twice in different orders. Several defects appeared only in some orderings.
- **The money controls fail closed:** no run ID or no valid approval means no call, and an ambiguous paid outcome stops the job rather than retrying it.
- **The avatar question is open and separate.** Public Hugging Face Spaces for MuseTalk and LatentSync produced unusable results in screening, and those Spaces differ from the upstream models. Nothing in this repository depends on an avatar being chosen.

## 7. Recommended next steps

1. Implement real credential loading and per-provider hosts, then review that code specifically for secret leakage.
2. Owner creates the three accounts and supplies research sources for the first topic.
3. Run the $5 proof video, watch it, and record actual against estimated cost per provider.
4. Start the YouTube audit in parallel; it is a calendar wait, not engineering work.
