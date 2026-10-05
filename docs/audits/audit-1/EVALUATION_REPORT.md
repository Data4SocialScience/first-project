# Independent evaluation: automated video pipeline

**Subject:** `video_pipeline`, branch `main`, commit `300feb2375accd7675cce20599ab0398521f77dd` (tree clean at start and end)
**Evaluation run:** 2026-09-25 · **Package revalidated:** 2026-09-26 · **Spend:** $0 · **Network:** none (loopback-only guard, zero blocked attempts) · **Subject modified:** no

Companion files: `findings.json` (28 findings), `evidence/` (38 numbered outputs plus probes and frames), `method.md`, `verification_log.md`.

---

## Verdict

**Do not approve an M4.5 budget on the strength of this repository.** Two things are true at once:

1. **Real, working parts exist.** The domain contracts, the timeline schema and its validation, the edit
   planner and compiler, the FFmpeg filter-graph renderer (for short timelines), the hash-bound approval
   records, the default-deny HTTP client with host allowlist and loopback SSRF block, and a 30-second
   offline run that produces playable 16:9 and 9:16 files with owner-insert fixtures. The engineering at
   the level of individual mechanisms is often competent.
2. **The mechanisms that make those parts trustworthy are not connected to the path a user runs.** Spend
   limits, the kill switch, configuration-driven adapter selection, QC gating, human approvals and log
   redaction each exist as a class with passing tests. None of them is on the path a user runs, or on the
   path a paid call would take. Several of the checks the project reports as passing cannot fail.

### Genuinely real
- Offline end-to-end run: `vp demo offline-e2e` produces playable proxy, master and vertical files in
  ~30 s (evidence 011). This holds **only with the uncommitted renderer** (F01).
- Network policy: default `deny`, host allowlist, https-only, loopback refusal, 3-hop same-host
  redirects (F28).
- Timeline v1 validation, deterministic compiler, style-driven transitions, owner-insert placement at
  segment starts, EBU R128 loudness normalisation in the render (all review renders measure −14.0 LUFS).
- Nastaliq font bundling with its licence file. Urdu glyphs render connected and right-to-left in the
  final pixels, although wrapped in markup garbage (F09).
- No secrets anywhere in the 11-commit history (evidence 033).

### Overstated
- **"Swappable by configuration alone."** The pipeline hard-codes all 23 adapter IDs and ignores the
  profile. It then records the profile's hash as provenance for adapters that never ran (F05).
- **"Caps enforced by the ledger", "kill switch", "owner run approval".** None of them is in the paid-call
  path (F02). The tool writes its own "owner" approvals (F03).
- **"Technical/edit/policy QC: REAL (pipeline)".** The black, frozen and silence checks cannot fail (F06).
  No QC result gates anything (F07). Policy fails open (F13). Edit QC does not look at anchors,
  treatments or safe areas (F14).
- **"Approvals (CLI): REAL".** The pipeline approves itself. There is no command a human can use to
  approve (F08).
- **"Urdu verified in final pixels".** Every burned caption shows raw `\k0 … }` markup. The pixel test
  passes on a render with no captions (F09).
- **"External adapters REAL (disabled by policy)", "grounded research", "pin eleven_v3".** Seven of the
  eight adapters violate their own result contracts, none authenticates, none can reach a real host, the
  script writer discards the LLM's script, and "research" marks invented sources as *supported*
  (F04, F10, F12).
- **"Structured logs + redaction: REAL (pipeline)".** Nothing logs. The redactor raises on every string
  (F15).
- **"Test suite 136 passed, clean lint/mypy".** This is true only on the developer's disk. The committed
  HEAD fails collection, and mypy and ruff both fail on it (F01).

### What breaks first in production
1. **The first clone or CI run.** `vp.media` is missing, so nothing imports (F01).
2. **The first real provider call.** It is sent with the literal header `Bearer <from-secret-store>` to
   `example.api.local`. If that were fixed, the paid result would then fail contract validation and be
   discarded, and a re-run pays again (F04, F24).
3. **The first real narration.** ElevenLabs would be asked to read the script's JSON, escape codes
   included, cut at 5,000 characters (11% of an 8-minute Urdu script). A 402 refusal becomes a 0-byte
   "success" recorded as $0 (F12).
4. **The first 8-minute video.** The master render exceeds the adapter's hard-coded 300 s FFmpeg timeout.
   FFmpeg's working set reached about 6.9 GB (F20).
5. **The first Short or fast-explainer video.** It ships with `\k0` control codes burned into every
   caption (F09).

### What I would insist on before real money is spent
1. Commit `src/vp/media/` (fix the `media/` ignore rule), and make CI green from a fresh clone.
2. Put the ledger in the call path. Every paid request must reserve before sending, check the kill switch,
   check a budget taken from an approval record the tool cannot write (stored outside `artifacts/` and
   not created by any CLI or test), settle against provider-reported usage, and refuse to send when
   `run_id` is missing. Delete the four existing `approved_by: owner` files.
3. Make the pipeline select adapters from the frozen profile. Add a test that runs the pipeline with a
   swapped binding and asserts on the stage-run adapter ID.
4. Make QC gate: a failed technical, edit or policy check must stop before Approval 2 and before master
   render. Fix `-loglevel`/`-an` in the scan. QC the master and the 9:16. Make policy require a rights
   record for **every** included component.
5. Give humans the approvals: `vp approve`, a resumable job, and no default auto-approve.
6. Validate adapter results against their contracts in the adapter tests. Test the voice adapter with the
   real script artifact format and a provider error body.
7. Render one 8-minute and one 20-minute timeline at the master preset before M4.5 and record time and
   memory.

---

## Findings

Findings are ordered by consequence. Each lists its evidence; exact reproduction steps are in
`findings.json`.

### F02 · CRITICAL · No spend control is in the paid-call path
`ProviderHTTPClient._assert_permitted` (`src/vp/providers/http.py:97-130`) checks the policy environment
variable, the allowlist, https, and whether a run-approval JSON file exists, **but only if `run_id` is
not None** (`:126`). Nothing in `src/` ever sets `ctx.extra["run_id"]`, and `StageRunner` creates the
adapter context without `extra` (`src/vp/stages.py:117`). As a result, every adapter call made through
the pipeline skips the approval gate. The approval's `max_budget_minor` is checked for presence only
(`:51`). The kill switch is consulted only by `LedgerService.submit()`, which no adapter or client calls.
Outside tests, the only ledger use is `pipeline.py:435-447` (zero-cost reserve and release).
- `ledger_probe_v2` P3/P4: with the kill switch **on** and an approval budget of 1 minor unit, five POSTs
  through the client all returned 200 (evidence 016).
- `approval_gate_probe` A: with no approval file at all and `run_id=None`, the call succeeds
  (evidence 021).

The owner's plan for M4.5 (PLANS.md "Execute real pipeline run with spend ledger tracking each
reserve/commit") depends on controls that are absent from the only route to a provider.

### F01 · HIGH · The renderer was never committed; HEAD cannot run
`.gitignore:23` (`media/`) matches `src/vp/media/`: `ffmpeg.py`, `renderer.py`, `captions.py` and
`interchange.py` (796 lines). `git log --all -- src/vp/media` is empty, and no tag m0–m5 contains the
package. On a fresh clone of HEAD, pytest stops with 3 collection errors (`No module named 'vp.media'`),
mypy reports 9 errors and ruff reports 4 (evidence 006, 007). CI (`.github/workflows/ci.yml`) would fail.
With the four ignored files copied from the developer's tree, the suite is 136/136, and ruff, format and
mypy are clean (evidence 009). "Clean committed state" was accurate only in the sense that git reports a
clean tree. The product's core has no version history.

### F03 · HIGH · The tooling writes owner approvals
`vp demo dry-run-m45` writes `dryrun_step1.json` ($5), `dryrun_step2.json` ($12) and
`dryrun_token_verified.json` ($15), each with `"approved_by": "owner"` (`cli.py:430-514`).
`tests/test_remote_gpu.py:107` writes `run_gpu_test.json` ($10). All four are present in the subject's
working tree now (evidence 020), and the gate accepts them (evidence 021 C).

### F04 · HIGH · The "real provider" adapters are mocks in shape only
I ran each adapter the way `StageRunner` does, including `ResultType.model_validate(raw)`, which the
project's tests skip (evidence 018).
- **Contract violations.** Voice, research, script, shot planning, metadata and video generation raise
  "Extra inputs are not permitted" after the HTTP call has been made. Only the stock adapter validates.
- **No authentication, no real host.** Every request carries `Authorization: Bearer <from-secret-store>`
  and is allowlisted to `example.api.local` only.
- **Script writer.** It calls the LLM, then emits the hard-coded template "Today we explore {topic}. /
  Here is what you need to know about {topic}." (`external.py:307-338`).
- **Shot planner and metadata.** They never call the LLM. The metadata adapter emits the fixed
  description "Engaging description with grounded citations."
- **Video generation.** It submits, checks status once, and fetches immediately without polling. A
  "not ready" 404 body is stored as `video/mp4`.

### F05 · HIGH · Configuration cannot swap any provider
I bound voice to `example_elevenlabs_voice` and avatar to `mock_external_avatar` in `offline_fake.yaml`
and ran the demo. It completed, the stage runs show `fake_voice` and `placeholder_avatar`, and the job
row stores the **edited** profile's hash (evidence 022). `pipeline.py` has 23 literal `adapter_id=`
values (lines 194-816). `validate_profile(...)` resolves versions and fallbacks, and the result is
discarded (`:147`). Profile `fallbacks` and `max_repairs` have no reader. This fails the brief's defining
requirement (§2.3) and M5's "plugs in by configuration alone".

### F06 · HIGH · Three technical QC checks cannot fail
`run_ffmpeg` always prepends `-loglevel error` (`src/vp/media/ffmpeg.py:39`). `blackdetect`,
`freezedetect` and `silencedetect` log at info level, so the regex scan in `render_adapters.py:176-198`
never sees them, and `-an` drops the audio path in any case. A 12 s all-black, digitally silent file
passed `no_black_gaps`, `no_frozen_gaps` and `no_long_silence`. The same filters at info level found all
three (evidence 012). Every such "passed" line in `artifacts/review` was produced by a check that cannot
fail.

### F07 · HIGH · QC never gates; master and 9:16 are never checked
In the default demo, policy QC returned `fail` / `publishing_blocked: true`. Approval 2 was still
recorded, the master was rendered, the dry-run publish ran, and the job ended as `delivered_dry_run`
(evidence 011). `publishing_blocked` and `.overall` are written into the report and never read. Only
the proxy gets technical QC. There is no repair or fallback loop (§5.12).

### F08 · HIGH · Approvals are self-granted
The CLI default is `--auto-approve`, with `decided_by="cli:auto"`. `--wait-approvals` fails with
`ApprovalError: approval1 is pending` and rolls the job back. No command exists to approve, list, resume
or run intake (evidence 013). The review MANIFEST records approvals by "owner_standin".

### F09 · HIGH · Burned captions show raw markup; the Urdu pixel test is a tautology
`captions.py:68-74` joins words with `\k0` outside override braces and wraps the line in an extra
`{…}`. libass draws `\k0` and `}` as text. Frames from `eval_fast_explainer_ur_master.mp4` and the
English master show `{طیاروں\k0کاغذی\k0یہ` and `Today\k0we\k0are}`
(`evidence/frames/ur_master_caption_4p8s.png`, `en_master_caption_1p0s.png`). The pixel test's assertion
`abs(during-before) > 0.01 or during > 0` passes on a render with **no captions** (evidence 025).

### F10 · HIGH · "Grounded research" certifies fabricated sources
When the LLM names two invented URLs, they become `SourceRecord`s whose "content hash" is the hash of
the LLM's own title text, and the single synthetic claim `c1` is marked `supported`, "Grounded in
verified sources". An owner-supplied URL that the allowlist blocks has its exception swallowed, is
"hashed" from the URL string, and is also marked `supported` (evidence 018 R1/R2). This reverses §5.9.

### F11 · HIGH · Remote-GPU pod: default credential, path traversal, invented GPU-seconds
With `VP_REMOTE_GPU_TOKEN` unset, `create_pod_app()` accepts `mock-gpu-token`, which is committed at
`service.py:51`. `startup.sh` binds plain HTTP on `0.0.0.0`. A `job_id` of `..` allowed a read of a file
outside the work directory and a recursive delete of the work directory's parent, tested in a temp
sandbox (evidence 023). `estimated_gpu_seconds` is `0.45 × requested duration`, not a measurement. This
is the component that will receive the owner's face and voice.

### F12 · HIGH · The voice adapter would narrate JSON, truncated; a refusal becomes a free, silent success
The pipeline passes the script **JSON artifact** as `text_ref`. The ElevenLabs adapter sends its bytes
verbatim (`external.py:513-521`), including `\uXXXX` escapes and the stored raw LLM response, cut at
5,000 characters. For an 8-minute Urdu script, 760 of 6,732 letters (11%) would reach TTS, as escape
text (evidence 019). An HTTP 402 (as seen by the owner on 2026-09-18) produces a 0-byte `audio/wav` and
a cost of `$0, "mock (no live call)"`, which is hard-coded (evidence 018 V3).

### F13 · HIGH · Policy QC fails open
`OfflinePipeline.run(owner_inserts=[])` returns policy `pass` and `publishing_blocked: false` (evidence
031), even though the fake stock records say "no real licence — never publish". Only tenant-wide rights
rows are checked. Components without a row pass, and the disclosure check is hard-coded to pass.

### F14 · HIGH · Edit QC does not check anchors, treatments or safe areas
I moved an owner insert 7 s off its anchor, changed its treatment to `split_screen` and set every caption
margin to 0. Edit QC returned `pass` with no failed checks (evidence 031). The insert checks test
presence and track only. `caption_safe` discards the margin (`_ = margin`).

### F15–F27 (MEDIUM/LOW), in brief
- **F15:** `_redact` raises `re.error` on any string and is wired nowhere. The pipeline emits no logs.
  Header redaction misses `xi-api-key` (evidence 014).
- **F16:** The avatar benchmark hard-codes `status: PASS`. Its "frozen narration" is 1 KB of zeros.
- **F17:** The ledger double-counts settled spend (500 counted as 1,000). A daily-cap breach does not
  set the kill switch; the test matches only the message text. No concurrency control exists
  (evidence 016).
- **F18:** Review edits create versions that nothing can render. Approvals are not invalidated. Anchor,
  treatment and style edits are not available.
- **F19:** 9:16 is a centre crop of every clip. It overrides the owner insert's declared blur-fill,
  never flags a scene, and is never QC'd.
- **F20:** The fixed fake script means every run is about 11 s. An 8-minute master times out at the
  adapter's 300 s limit; FFmpeg reached about 6.9 GB (evidence 030).
- **F21:** The stock adapter accepts licence "unknown", stores a 403 HTML page as `video/mp4`, and
  mangles queries containing `&` or `#`.
- **F22:** `owner_media_leaves_machine` is `False` everywhere, including in the external-avatar
  template, and nothing reads it.
- **F23:** STATUS and docs: "concurrency locks" and `vp quarantine list` do not exist. The adapter count
  is wrong. evidence_review is mislabelled test-only. The golden 9:16 is 540×960.
- **F24:** The cache key includes `job_id`, so identical re-runs never hit (evidence 034).
- **F25:** Migration 0001 is `create_all()` of the current models.
- **F26:** Deletion traversal goes one level deep and leaves rows pointing at deleted objects.
- **F27:** The brief copy in the repo is not verbatim (line 16).

### On the self-audit
The HEAD commit relabels Temporal, remote-GPU, the mock avatar and J/L cuts as test-only. Those
relabellings are accurate. It also lists evidence_review as test-only, which is wrong (the pipeline runs
it). It leaves **QC, approvals, captions, logging, profile resolution and the adapter registry** at
`REAL (pipeline)`, and none of those survives a direct test (F05–F09, F13–F15). The audit asked "is it
called from the pipeline?" but not "does it do what the row says?". The largest omission is that the
code STATUS describes is not the code HEAD contains (F01).

---

## Conformance with the build brief

Status key: **Met** / **Partial** / **Missing** / **Deferred** (to M4.5 or M6, not graded as a failure).

| Brief § | Requirement | Status | Basis |
|---|---|---|---|
| 1 | Safe repo, defensive .gitignore, verbatim brief | Partial | The ignore rule excludes source (F01); brief edited (F27) |
| 2.1 | Full production sequence | Partial | Offline sequence runs; approvals self-granted, QC non-gating, no repair/fallback (F07, F08) |
| 2.2 | Mixed sources in one video incl. owner photo + clip | Met (fixtures) | evidence 011, frames |
| 2.3 | Replaceable by configuration; frozen-input comparison | Missing (pipeline) | F05 |
| 2.4 | Targets config, override order, freeze + hash | Met | test_targets; resolved and hashed in the pipeline |
| 2.4 | Long-form 8 min / 2–20 min | Missing | F20 |
| 3 | Windows, uv, lockfile, no Docker/WSL | Met | evidence 003 |
| 4.1 | Default/CI offline, zero paid | Met (in intent); CI broken by F01 | |
| 4.2 | Run-specific owner approval for paid calls | Missing | F02, F03 |
| 4.4–4.5 | Secret refs only; no exposure | Partial | No secrets committed (F28); redaction broken (F15); adapters never load a secret (F04) |
| 4.6 | Central HTTP client: allowlist, redirects, limits, redaction | Partial | Allowlist and redirects real; redaction incomplete (F15) |
| 4.7 | Dry-run + intent record | Met | Dry-run publisher |
| 5.1 | Control plane: CLI + HTTP API for intake/status/cancel/approvals | Missing | F08; only demo, review and interchange commands |
| 5.2 | Temporal top-level workflow per video | Partial | Test-only skeleton; user path is a sync loop (STATUS acknowledges) |
| 5.3 | Remote-GPU protocol + reference pod service | Partial | Protocol client exists; pod insecure, no model, fabricated GPU-seconds (F11) |
| 5.4 | Contracts, registry, manifests, contract suite | Partial | Registry and contracts real; external adapters fail their contracts (F04); manifest flags unused (F22) |
| 5.5 | Profiles validated, frozen, hashed; three profiles shipped | Partial | Shipped and hashed, but not used for selection (F05) |
| 5.6 | Avatar contract, placeholder, template, integration path | Partial | Contract and placeholder real; template misdeclares data egress (F22) |
| 5.7 | Licence record per clip; never use a clip without one | Missing | F13, F21 |
| 5.8 | Owner inserts pinned, anchored, conflicts block | Partial | Compiler honours anchors (tests); QC does not verify (F14); 9:16 overrides treatment (F19); analysis is fake |
| 5.9 | Research/evidence, fail closed | Missing (real path) | F10; offline path skips research (`claim_bearing: False` hard-coded) |
| 5.10 | Artifact store, lineage, tenant-scoped cache | Partial | Filesystem store and lineage real; cache never reuses (F24); S3 not implemented |
| 5.11 | Ledger state machine, caps, kill switch, idempotency, reconciliation | Partial (library) / Missing (wired) | F02, F17 |
| 5.12 | QC lifecycle, repair/fallback, no fake metrics | Missing | F06, F07, F14, F16 |
| 5.13 | Contemporary edit feature set, derived 9:16, review UI, OTIO | Partial | Renderer features real on short timelines; 9:16 centre crop (F19); review edits dead-end (F18); Resolve unverified (acknowledged) |
| 5.14 | Declarative timeline, renderer spike, Urdu verified in pixels | Partial | Timeline real; Remotion leg blocked (acknowledged); captions broken (F09) |
| 5.15 | Publishing adapter, dry-run default | Met (dry-run) / Deferred (M6 live) | |
| 5.16 | Rights model, fail-closed publishing hooks, deletion traversal | Partial | Model exists; hooks fail open (F13); traversal shallow (F26); full flow Deferred (M6) |
| 5.17 | Structured logs, correlation IDs, redaction, metrics | Missing | F15; `ops-summary` exists |
| 6 | Bench harness: isolation, seeds, blind review, scores | Partial | Avatar isolation runner with hard-coded PASS (F16); blind review re-scoped to M6 without basis |
| 7 | Required test list; lint/type/format in CI | Partial | Many tests; several tautological (F09, F17); CI red on HEAD (F01); no quarantine tests (F23) |
| 8 | Documentation set | Partial | All files exist; several describe nonexistent controls (F02, F23) |
| M2 | Clean checkout runs offline workflow < 10 min | Missing on HEAD / Met with uncommitted files | F01 |
| M3 | Golden edit both ratios; Resolve round-trip; no fake metrics | Partial | Golden 9:16 at proxy resolution only (F23); Resolve unverified; fake metrics present (F06, F16) |
| M4 | Mock-server integration tests; zero live calls | Partial | Tests pass because they skip result validation (F04) |
| M4.5 | First real video | Deferred | Not graded. Its preconditions are not in place (F02, F04, F12, F20) |
| M5 | Mock avatar plugs in by config; remote-GPU end to end | Missing / Partial | F05; pod exercised only in-process (F11) |
| M6 | Delivery, rights, deletion, hardening | Deferred | |
| §11 | ENGINEERING_COMPLETE | Not reached | F01, F05, F07, F08, F09, F18 |

---

## Assurance about this evaluation
- The subject repository was read only. Its HEAD and status were re-checked at the end (see the last
  integrity entry of `verification_log.md`).
- No provider was contacted. `evidence/netlog/netguard.jsonl` contains only `guard_active` records.
- Every finding is backed by a command whose output is saved under `evidence/`. Anything argued from code
  alone says so (F17's race).
- The deliverable schema, all 56 finding-to-evidence references, every cited source file/line, both clone
  heads, and the subject's final clean state were machine-checked (`evidence/036_package_validation.txt`).
- The critical spend-control probe was rerun independently on 2026-09-26 and reproduced the result:
  five mock paid requests succeeded with the kill switch on and a one-minor-unit approval budget
  (`evidence/037_critical_spend_recheck.txt`).
- Limitations and blind spots are listed in `method.md`.
