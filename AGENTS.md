# AGENTS.md — repository operating instructions

Concise rules and the actual commands. Detailed architecture lives in `docs/`.
Keep this file current in the same commit as behaviour changes.
Update `docs/PROGRESS.md` in every PR: each task status, real-run rows, blockers
or decisions needed, and a dated newest-first line of what changed. Do not invent
owner scores or grant Approval 1 or 2.

## Ground rules

- `coordination/` is the saved copy of the notes of the coordinator and the leads (rules, the
  owner's decisions, handovers). It is written only by `coordination/tools/save_notes.sh`, never
  by hand in a working copy. To take over the work, start with `coordination/START_HERE.md`.
- Default and CI profile is `offline_fake`: zero external network, zero paid
  calls. Network policy is controlled by `VP_NETWORK_POLICY`: default is `"deny"`
  (all outbound HTTP calls blocked); `"allow_listed"` permits outbound HTTPS calls
  only to hosts in the adapter's manifest allowlist, plus a cited-page read of a
  public https URL the search tool already returned. Under `"allow_listed"`, loopback
  addresses (`127.0.0.1`, `localhost`) are strictly blocked unless `VP_ALLOW_LOOPBACK_MOCK=1`
  is set in the test fixture. No other policy values exist.
- Spend limits (owner decision, 24 Dec 2026): $4.00 per UTC day across all
  providers, a warning at $3.00, at most $3.00 per video (long-form or
  Short, presenter work included). Only an edit to `config/targets.yaml` can raise them; a brief,
  prompt, profile or typed cap is refused above them (`docs/TARGETS.md`). One exception (owner,
  28 Dec 2026): on the owner's own words in the chat, `vp spend raise-day` raises the day's limit
  for that one UTC day, to at most $10.00; the other limits do not move.
- The daily cap and kill switch count every session on this computer together,
  in one shared record, on Windows at `C:\ProgramData\content-engine\spend.db`
  (UTC day). Its place is written per operating system in
  `fixed_record_path` (`src/vp/ledger/shared.py`) and is never read from the
  environment, so every Windows account counts against the same $4.00. The owner
  creates it once with `vp spend init --by <name>`, which also prints the one
  administrator command that lets a second account write it; while the record is
  missing, damaged, locked or unwritable no paid call is made. `vp spend status`
  shows today's total, what is left, the kill switch and any reservation that was
  never sent; `vp spend kill-switch on|off --by <name> --reason <why>` changes
  the switch, and `vp spend release <entry> --by <name> --reason <why>` gives
  back a reservation that no call was sent for. A reservation the kill switch
  refuses is given back by itself. Live `vp run`/`vp resume` and the one-prompt
  session print what is left first. Tests use their own record per test and fail
  if the real one changes.
- Never stage secrets, media, model weights, generated artifacts, owner media
  or private blind-review mappings. Stage explicit paths; check
  `git status --short` and the staged diff before every commit.
- Approvals record whose they are (`approvals.approver_role`). `vp approve`
  needs `--by <your name>` (no default; "owner" and other non-names are
  refused). Only `--as-owner`, or `approver_role: owner` in the gitignored owner
  profile, records the owner's approval; anything else is a DEVELOPER TEST,
  shown as such everywhere, and that job can never be published (a real
  publisher needs two owner approvals). `--auto-approve` is refused on a real
  or paid job. Rows decided before 24 Dec 2026 are `unknown`, not the owner's.
  There is no login yet: `--as-owner` is the word of the person at the keyboard.
  A job database made by an earlier version is brought up to date when it is
  opened (`src/vp/db/upgrade.py`), so an older job still opens; its approvals
  keep their decision, name and date and read as `unknown`.
- Job records: one file per job in `.vp_jobs/<job_id>.json` (cwd, work folder
  and repository), written atomically so concurrent jobs never overwrite each
  other; the old shared `.vp_jobs.json` is read only. Tests set
  `VP_JOBS_REGISTRY_DIR` to a temporary folder and fail if real records change.
- Windows host, PowerShell; the local service stack is driven through Git Bash
  explicitly (`C:\Program Files\Git\bin\bash.exe`). Never WSL, never Docker.
- All Python commands go through `uv run` (project venv, Python 3.12).
- Milestone tags (`m0`, `m1`, …) are only ever attached to green states.

## Commands

| Purpose | Command | Available since |
|---|---|---|
| Install/sync locked dependencies | `uv sync` | m1 |
| Run all tests (offline) | `uv run pytest -q` | m1 |
| Run one test file | `uv run pytest tests/test_ledger.py -q` | m1 |
| Lint | `uv run ruff check .` | m1 |
| Format check / apply | `uv run ruff format --check .` / `uv run ruff format .` | m1 |
| Type-check | `uv run mypy src` | m1 |
| DB migrations upgrade / downgrade / status | `uv run alembic upgrade head` / `downgrade -1` / `history` | m1 |
| CLI entry point | `uv run vp --help` | m1 |
| Start local services (Postgres, S3, Temporal) | `& "C:\Program Files\Git\bin\bash.exe" C:\Users\L14\tools\content-engine-stack\stack.sh start` | m2 (needed at runtime) |
| Services status / stop | same with `status` / `stop` | — |
| Offline end-to-end demo (fixtures, no network) | `uv run vp demo offline-e2e` | m2 |
| Run full multi-style offline evaluation pipeline | `uv run python scripts/run_eval_pipeline.py` | m5 |
| Run evaluation harness (bench) | `uv run vp bench --help` | m6 |
| Page on which a person judges real shots | `uv run python scripts/label_page.py --help` | — |
| Test of the picture checker (`trial` and `run` are paid) | `uv run python scripts/visual_eval.py --help` | — |
| One-prompt session; gates stay in the session | `uv run python scripts/vp_once.py "<topic>"` | — |
| Continue a stopped test video, the same job (`--interrupted` after a power cut) | `uv run python scripts/vp_once.py --go-on <work folder>` | — |

`scripts/vp_once.py` reads gitignored `config/owner_profile.yaml` (copy
`config/owner_profile.example.yaml`). Words before `|` may set language, format,
duration, profile, audience, approver, presenter, way of speaking (`teacher` or `friend`), and
script style (`news`, `explainer`, or `marketing`). The topic stays after `|`. It asks for a missing
spend cap, shows the filled brief, and continues only after a yes. Approval 1 and Approval 2 each need
their own yes after the script or the preview is shown. The driver shells out to
`vp run`, `vp resume`, `vp approvals show`, and `vp approve`. A production
`vp run` is started with `VP_NETWORK_POLICY=allow_listed`. The registered profile
names the text provider and model. An English script is budgeted at
`english_chars_per_second` (16) and an Urdu one at `urdu_chars_per_second` (13.5, measured with
the voice of the profiles; measure again when the voice changes). Read it with `chars_per_second_for(targets, language)`; never write a speed as a
number (`tests/test_speaking_speed.py`). The voice and its model are the `voice` binding of the profile. `src/vp/voice/`
prepares speech for any provider: `spoken.py` writes numbers, dates and money out while captions
keep the script's words, `parts.py` cuts at sentence ends into parts of at most 40 s, `sound.py`
finds clear faults and joins the parts (docs/VOICE.md). A faulty part is made once more, never twice.
`listen.py` names places to check by ear when the listener is installed; it never orders a retake or stops a run, and tests run without it.
Test fakes for speech need an audible tone, because silence is a fault. Stock vision uses
`VP_M1_PROVIDER`, so an OpenAI profile does not call Ollama. Voice stays
ElevenLabs and asks for `wav_24000`, so the saved narration is WAV. English captions use bundled Noto Sans at 64px or below. Urdu captions keep the style-profile face. A number card uses the brief canvas, so 9:16 is 1080x1920, and an English figure uses Noto Sans. A 9:16 search prefers a portrait Pixabay file when one is present. Crash and ruins tags stay out unless the subject names them. A long-form one-prompt brief sets `render_short: false`. The script writes 4-6 `visuals` per line as search hints, never spoken, and the plan keeps at least three `alternates` per shot. A shot with no footage tries its alternates (free tag probe first), then one text call that picks a subject only from tags real clips carry, then Openverse, then a card. Stock searches Pixabay and, when `PEXELS_API_KEY` is set, Pexels too; Pexels ids are `pexels:<id>`. Coverr (`providers/coverr.py`, `COVERR_API_KEY`) is built but off: see the rules at the top of that file before setting `ENABLED`. Approval 2 shows a replaced subject. Rehearsal stays on `deny` and does not select a text provider. It does
not pass `--auto-approve`. It writes `run_approvals/<job>.json` only after the
brief yes and a typed cap such as `$2.00`. A name or yes does not authorize the
cap. `$2` does not match `$2.00`. A quote, backtick, or full stop around `yes`
is ignored, but a reply of two or more words at Approval 1 is a brief
correction: it is appended to the topic and a new job starts after a fresh
brief yes, with a new paid run. A single word that is not yes stops the session.
Scripted answers cannot launch the real `vp`
command. Approval 1 prints the hook and any unsupported or single-source claim
from the gate text. Approval 2 prints the proxy, the QC counts, the clip
licence, and the bundle hash. A gate that shows `WARNING` accepts only the word
`yes`. `vp approve --seen-hash` checks that the checkpoint still matches the
hash on screen. That check detects drift. It is not proof the person read the
screen, and a manual `vp approve` without the flag still works. The session
stops when the spend file has under 20 minutes left. A paid call also refuses a spend
file with no `expires_at`. Avatar is planned only when the brief says presenter
`photo` or `footage`. OpenAI and Gemini calls reserve a worst case that includes
web search, and the ledger records the token and character credits for every
call that can spend. A face profile asks for the
presenter before the resume that can dispatch one, and a GPU capacity failure
does not start a second paid job.

## Test discipline

- Before changing script prompts, read `docs/guides/SCRIPT_STORYTELLING_GUIDE.md`.
- M1 (brief, research, script; details in `docs/M1_BRIEF_RESEARCH_SCRIPT.md`): `vp run` validates
  briefs via `src/vp/brief.py` before any provider call. `script_style` (`news`, `explainer`,
  `marketing`) selects `config/style_guides/script_<style>_<lang>.md`, the outline beats and prompt
  version `<style>_<lang>_v3` (`src/vp/script_styles.py`); briefs without it keep the legacy Urdu news
  guide. News omits `audience_impact` when sources do not name a local or household effect; explainer
  omits the everyday example when the excerpts give none. Marketing sources are the brief's
  `offer_facts` (`src_offer_N`, no web search). Research with a
  `script_style` uses bilingual/region/fact-check queries (explainer skips the local-impact angle),
  caps two pages per publisher, treats only
  page or search-hit dates as confirmed, and records `research_summary` (shown at Approval 1).
  News and explainer do not start the script unless two independent sources remain
  (same publisher domain or the same wire body counts as one; a time-sensitive brief
  also needs a confirmed date). The failure message is `not enough sourced material`.
  A claim id is never proof: evidence review compares every spoken sentence with the
  saved sources, and code checks the quote and the numbers in its reply.
  The script is written from those claim ids and the saved excerpts, aimed at 90
  percent of the existing character cap, with one shorten if it is still over. A
  spoken number or link that is not in those excerpts is removed before that repair,
  and a bare host in the script counts as carried when a saved excerpt link starts
  with that host. A sentence that names the audience region is removed when the
  excerpts do not name that region; a short remainder then gets one length repair,
  and a repair that brings the region or a new number back stops the run. A
  length repair may only expand a claim already in the script and the excerpts.
  A sentence-initial capital is grammar, not a new name, when the word is a
  known opener, a gerund of six or more letters ending in -ing, or is followed by
  a comma; a contraction such as `Don't` is never a name; a new name mid-sentence
  still stops the repair.
  An English script that ends mid-sentence fails before Approval 1, and that
  failure does not start another repair. A
  shorten that lands under the window is replaced by a local trim of the longer
  draft. An evidence rewrite that adds unsupported claims stops on the earlier
  claims. An outline that is not three cited key points is repaired once. A claim
  id counts when that claim lists a source id. The outline request key includes
  the instructions, so a changed outline prompt is a new call. A search key
  includes the queries, so a supplemental search is a new call. A settled paid
  response is kept beside the job database and reused on resume. A news shot
  plan that omits shot size is completed from the spoken sentences, wide then
  medium then close, for the narration length. The sizes are only a mix of pictures:
  length and order are free inside the style range, and the rhythm is measured on the
  finished file. A topic still wrapped in angle brackets starts no job. Text stages fail when they
  exceed `VP_TEXT_STAGE_TIMEOUT_S` (default 180). Marketing evidence review does not
  search the web. Per-stage spend, including a stage that then failed, is in
  `spend-stages.json` and on the session screen when a run stops.
  Evidence review checks every sentence, questions included; A4 then strips leftover
  unsupported clauses before fail-closed. The
  owner writes the run approval for live runs; never mint it. Text stages follow `VP_M1_PROVIDER`
  (`ollama`, `gemini`, `openai`, or `openrouter`; `openapi` means OpenAI; OpenRouter only when named,
  with the model from the profile's `text_model`). Unset keeps Ollama when `OLLAMA_API_KEY`
  is set. Gemini and OpenAI research use that provider's search tool, then read each
  cited public https page and save that text. A page that cannot be read is not a
  verified source. A link-only citation is not saved as the excerpt.
  `VP_M1_MODEL` overrides the model. A failed provider is not swapped automatically.
  A manual `vp resume` for a live job needs `VP_NETWORK_POLICY=allow_listed` and
  `VP_RUN_APPROVALS_DIR` pointing at that job's `run_approvals`; the resume takes
  the text provider and model from the job's stack profile when the environment
  names none and the policy is `allow_listed`, and an expired or spent
  authorization stops it.
- Before changing footage selection or editing, read `docs/guides/VISUAL_EDITING_TASK.md`.
- A pipeline change is complete only after a real run produces a video and the owner approves both gates.
- `uv run pytest -q` must pass with no local services running (unit/schema/
  migration tests run on SQLite-backed variants) and no paid calls.
- Tests that need Temporal use the SDK's in-process test environment.
- Real integration tests are marked `real_integration` and deselected by default.
- Task 15 uses short concrete stock subjects, strict tag relevance, and one exact
  subject-phrase fallback before narration; do not replace these with curated IDs.
- Task 16 adds sentence-level visual intents via `config/style_guides/visual_news.md`.
- Picture direction (`src/vp/visuals/direct.py`, called by the Pixabay stock step) sets one world and mood
  for the video, gives three ideas per shot, compares clips on the spoken words. `src/vp/visuals/settle.py`
  then looks further for every doubtful shot by itself; it never shows a clip against its words, and stops
  the run before the voice when more than a quarter of the shots stay doubtful.
  After the cut `_last_look` in `pipeline.py` checks each library picture against the words now spoken
  over it and exchanges only what goes against them. `src/vp/visuals/shown.py` keeps the clips of the
  client's last videos out of a new one.
  `VP_PICTURE_DIRECTION=off` turns it off; the test suite does so, except
  `tests/test_picture_direction.py` and `tests/test_last_look.py`.
  A candidate is reviewed against the spoken sentence, not against the plan's
  `context` word, so `IN CONTEXT february` can no longer score an obvious cable
  shot as irrelevant. Strict visual selection prefers subject score >=8 at the
  requested shot size; when the review budget finds none, the best reviewed
  candidate scoring >=6 that is not `obviously_else` is used at any size and
  recorded as its actual shot size; below 6 the scene still fails. Unique
  Pixabay identities are checked in compiler/QC;
  only an explicit owner curation override permits reuse and is flagged at gate 2.
  When a scene's planned subject has no Pixabay tag match, its planned query words
  are tried once, and each scene may take its share of the candidate budget up to
  ten clips, so a paced plan can reach its unique-clip minimum. A company,
  product or logo name is never a stock `main_subject` or query; the plan names
  the physical setting or object around it that the script describes. A strict
  scene reviews up to sixteen candidates, because a repeated subject uses up the
  first hits and a close-up often sits below the third result. A plural subject
  matches a singular Pixabay tag. A capitalised name in a planned subject is
  dropped before search (`GitHub screen` becomes `computer screen`); a subject
  with nothing plain left fails closed.
- To replace a pending/rejected preview, `uv run vp resume <job> --retry-edit`
  preserves a checkpoint snapshot, supersedes that preview review, revalidates
  approval 1 and reruns edit/QC; approval 2 must be granted again for the new hash.
  The retry keeps the Pixabay ids already on that preview out of the next search.

## Local services

Postgres `127.0.0.1:5432`, SeaweedFS S3 `127.0.0.1:9000`, Temporal
`127.0.0.1:7233` (UI `:8233`), FFmpeg `…\content-engine-stack\ffmpeg\bin`.
Always `127.0.0.1`, never `localhost`. Credentials come from the stack's own
init; reference them via env/secret refs, never hardcode.

## Explicit lip-sync pipeline inputs

When the stack binds `avatar` to `lipsync_avatar`, the normal pipeline requires
`brief.lipsync` with the existing explicit scene bridge configuration. Local
intake binds the presenter to the canonical narration SHA256 before dispatch.
Explicit request files describe one whole-narration scene (<=45 seconds); automatic
long narration uses the batching path below. Preserve independent approval,
budget and output checks.
Focused proof: `uv run pytest -q tests/test_lipsync_inputs.py tests/test_supplied_narration.py tests/test_lipsync_avatar.py`.

The optional `tests/test_lipsync_pipeline_e2e.py` uses a real external package
subprocess and its local simulator. Supply `VP_TEST_AVATAR_ROOT` and
`VP_TEST_AVATAR_PYTHON` to exercise it; absent settings cause an explicit skip.
It renders synthetic fixtures only, uses both approval checkpoints, and proves
single submission and no duplicate narration. It grants no remote authority.

Real lip-sync artifacts must not use generic fixture face rights. Policy QC
requires evidence-backed, non-fixture presenter-hash and model rights records;
missing simulator provenance is treated as real. Only the explicit local fake
backend can record simulator provenance. Tests: `tests/test_lipsync_rights.py`.

Automatic lip-sync input preparation omits manual request/identity fields and
uses explicit source/hash, work directory, package paths and limits. It snapshots
canonical WAV bytes and invokes only local `create-request`; no remote authority
is generated. The selected package interpreter must contain the matching CLI.
Cross-repo tests exercise both explicit and automatic modes with fake backends.

Paid `lipsync_avatar` dispatch requires a hash-bound accepted `presenter_review`
covering the effective source interval before approval consumption or bridge
execution. Never generate an owner acceptance. Explicit fake runs stay local and
exempt. Adapter v1.2.0 prevents reuse of pre-gate cache entries. Regression proof:
`tests/test_presenter_review_gate.py` and `tests/test_lipsync_avatar.py`.
Automatic avatar approvals use a separate job/attempt-scoped identifier, never
silently consume the research/TTS approval, and retain existing budget controls.
Mutable backend bytes participate in stage cache identity; changing fake/real
configuration invalidates that cache. UNKNOWN_OUTCOME must not select a fallback
or replacement provider. Resume the recorded identity and attempt instead.

Long narration with automatic options now uses `lipsync_batch`: sample/frame-aligned
cuts, existing per-part request/bridge gates and silent ordered assembly. Preserve
per-part approvals and aggregate budget checks; do not turn the old direct-engine
$1 experiment into new product spending policy. Use `tests/test_lipsync_batch.py`
with explicit local Avatar environment paths for offline cross-repo proof.

Production `vp run` accepts registered profiles from `config/profiles/`, never an
arbitrary profile path or the removed `offline_fixture_rehearsal` flag. Use
`vp rehearse` with `offline_lipsync_rehearsal` for simulated, network-denied jobs;
its fake backend and dry-run publisher are rechecked on resume. Production Avatar
uses `ollama_cloud_elevenlabs_pixabay_lipsync` and requires a real backend plus
synthetic disclosure; this does not exempt fixture adapters or rights checks.

Paid Avatar preparation/dispatch requires the clean revision in
`config/lipsync_engine.json` and an interpreter importing that checkout. Retain
`.dispatch.json` and `.result.json` records: retries resume submitted identities
and reuse verified completed batch artifacts. Provider running time is distinct
from GPU utilization. Costs marked ESTIMATED must never settle an unknown bill.
The cross-repo offline CI workflow requires read-only `AVATAR_ENGINE_DEPLOY_KEY` access;
missing access or skipped integration cases must fail visibly.
