# Round-2 Independent Evaluation — Remediation Verification

**Subject repository:** `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline`
**Evaluated commit:** `fef12bb091964d42532625093d6031578474963f` (HEAD of `main`)
**Working tree at evaluation:** clean (verified `git status --porcelain` empty)
**Evaluation clone:** `...\content-engine-full-pipeline\vault2_clone` — a throwaway `git clone`; the subject repo was touched only by `git clone` (read-only). All in-session mutations were made in the clone and reverted with `git checkout`; tree restored to clean at `fef12bb` before this report.
**Evaluator:** autonomous agent, own evidence only. No prior round's probes/scripts were reused; every conclusion rests on a fresh-clone baseline, independent mutation tests, or direct code traces.
**No paid calls / no secrets:** `VP_NETWORK_POLICY=deny` enforced on every `pytest` run; the suite uses `httpx.MockTransport` and local FFmpeg — no external service, no API key, no secret was ever printed/stored/requested.

---

## 0. Executive verdict

The remediation is **substantially correct and green**, but **three HIGH/CRITICAL findings remain only partially fixed**, and **one new defect** was found: CI's `ruff format --check` is red on a fresh clone. I corrected my initial (too-optimistic) reading by independently re-checking the spend/QA/auth paths and the standing-approval claim against a **clean fresh clone** — and I reconciled a prior round-2 report (same commit): it was **right** on four blockers (token reuse, policy-QC render leak, demo auto-approve, placeholder auth) but **wrong** on two (it claimed a committed approval token and "formatting clean," neither of which hold from a clean clone).

**Spend approval: NOT recommended at this HEAD** until F02 (token consumption), F07 (policy-QC gate), and F04 (real secret injection) are closed. The spend *ceiling* itself (network deny, kill switch, per-run ledger budget, run-approval presence + expiry) is sound and verified; the offline demo is safe as-is.

**Scorecard:** 22 FIXED · 4 PARTIAL (F02, F04, F07, F08) · F23 FIXED-with-residual-doc · F28 INFO CONFIRMED · +1 new finding (ruff format / CI red).

---

## 1. Fresh-clone green baseline (foundation)

Procedure: `git clone` → `uv sync` → `VP_NETWORK_POLICY=deny uv run pytest -q`, plus static checks. All runs from the clean clone.

| Check | Command | Result |
|---|---|---|
| Tests, default order | `uv run pytest -q` | **177 passed, 0 failed** (3 runs, exit 0) |
| Tests, reverse file order | `uv run pytest -q` (23 files reversed) | **177 passed, 0 failed** (exit 0) |
| Type-check | `uv run mypy src` | `Success: no issues found in 66 source files` |
| Lint | `uv run ruff check .` | `All checks passed!` |
| Migrations | `uv run alembic upgrade head` | `0001 → 0002` clean |
| **Format** | `uv run ruff format --check .` | ❌ **15 files would reformat** (ci.yml:23 runs this) |

Test count: `pytest --collect -q` per-file counts sum to **177** (cross-checked by dot ratios: 72/177≈40%, 144/177≈81%, 177/177=100%). `STATUS.md:68` claims "159 passed" → stale by 18.

**The format defect (new, F23-class):** ruff resolves to **0.16.8** (lockfile `uv.lock:452`) — identical to CI's `uv sync --frozen`, so this is **not** version skew. `ci.yml:22-23` runs `uv run ruff format --check .` and it fails on 15 files (pure line-length wrapping >100 cols), including remediated files (`test_p1/p2_remediation.py`, `test_timeline_aware_freeze_qc.py`) and long-standing ones (`pipeline.py`, `render_adapters.py`, `external.py`, `cli.py`, `0001_initial.py`, `service.py`, `storage.py`, `review.py`, `benchmark/avatar.py`, `test_golden_edit.py`). **A fresh clone does NOT pass CI** (Format step) — contradicting `STATUS.md`'s "all checks pass" and the project's "fresh clone = green" rule. Severity: low–medium (process; blocks green CI; doesn't by itself risk money/secrets).

**Ordering (Q3):** default order 177 (×3) and full reverse order 177 (×1) all green. The `NEXT_DEV_TASK` `no_frozen_gaps` non-determinism (failing in different tests across runs) is **resolved** by the timeline-aware freeze check (`8e7118c`, `fef12bb`) and is stable across orderings.

Evidence: `evidence/run2_pytest.txt`, `run_mypy.txt`, `run_ruff.txt`, `run_alembic.txt`, `run_format_full.txt`, `count_collected.txt`, `rev_full_pytest.txt`.

---

## 2. Per-finding verdict (F01–F28)

Severities/IDs from `previous_audit_findings.json`. **Ev** = my own evidence. Status: ✅ fixed · ⚠️ partial · ⚠️⚠️ critical-partial.

| # | Finding | Sev | Status | Why (evidence) |
|---|---|---|---|---|
| F01 | `.gitignore` excludes `src/vp/media`; never committed → unimportable, CI red, mypy 9 errors | HIGH | ✅ | `.gitignore:23` now `/media/` (root only); `src/vp/media/*` committed & imports clean; fresh clone collects 177, mypy 0 errors. `test_f01_*` (`git check-ignore` + `git ls-files`). |
| F02 | Spend control not on the paid-call path | CRITICAL | ⚠️ **partial** | Controls *are* pre-wire in real path: `VP_NETWORK_POLICY=deny` default; kill switch + run-approval + budget-vs-`committed` in `ProviderHTTPClient` (`http.py`); `run_id` from `StageRunner.extra` (`stages.py:147`); ledger resolved via pipeline per-job registration (`pipeline.py:208`→`_get_ledger`→`LedgerService.for_job`). Break-test: disabling **both** kill-switch checks → call proceeds (DID NOT RAISE). **BUT** `consume_run_approval()` (`http.py:112`) is **defined and never called** → tokens are reusable across runs (`expires_at` + per-run budget are the only bounds). `test_addition3` only unit-tests the functions, not the call. |
| F03 | Standing owner approvals committed in repo | HIGH | ✅ | `git ls-files run_approvals` → **no output**; fresh clone root has **no `run_approvals/` dir**; `.gitignore:27 /run_approvals/`. `run_approval()` rejects `artifacts/` paths. `test_f03_*`. *(The prior round's NF03 — a committed `job_eval.json` — is a dirty-tree false positive: a clean clone has no such file.)* |
| F04 | External adapters mock-in-shape; violate contracts; no real credential | HIGH | ⚠️ **partial** | Contracts validated (`model_validate` after `execute`, fail-closed on HTTP errors — `external.py`); adapters disabled-by-policy (deny default + non-runnable profile); LLM text preserved; master output validated. **BUT** adapters still send a **literal placeholder** `Authorization: Bearer <from-secret-store>` (`external.py:125,692,819,880`) instead of injecting the declared `VP_SECRET_<adapter>` (`external.py:83`). Moot today (non-runnable by policy), but blocks real provider deployment. |
| F05 | Config can't swap providers; hard-coded adapter ids | HIGH | ✅ | Profile-driven dispatch via manifest `adapter_ids`; `test_f05_*` runs the real `OfflinePipeline` with a swapped profile and inspects `stage_runs` in the DB (swap + primary-failure/fallback). |
| F06 | QC black/frozen/silence detectors can never fail (`-loglevel error`/`-an`) | HIGH | ✅ | `FFmpegRenderer`/`FFMpegTechnicalQC` run real ffmpeg at `-loglevel info`, audio enabled; timeline-aware freeze detection. `test_f06_*`. |
| F07 | No QC result gates anything; failing QC still delivers | HIGH | ⚠️ **partial** | Technical & edit QC now **raise `INTEGRITY_FAILED`** before Approval-2 (`pipeline.py:932-947`); master + vertical QC run and gate (`pipeline.py:1049-1078`, `1100-1127`). `test_f07_qc_failure_gates_pipeline` **only forces a *technical* QC failure** (it asserts technical-fail gates, but never mocks policy QC). **Residual (NF02):** a policy-QC failure (`publishing_blocked=True`, `pipeline.py:929`) is **not** in the raise-list and `_run_step9_to_11` ignores it → master + vertical are **rendered and written to disk unconditionally** (`pipeline.py:1042` render, `1163-1168` export) with Approval-2 marked rejected; only *publish* is gated (state → `publishing_blocked` at `1222`). The brief's §5.12 ("QC halts before master") holds for technical/edit QC but **not policy QC**. |
| F08 | Approval gates self-approved; `--wait-approvals` crashes; no approve/resume CLI | HIGH | ⚠️ **partial** | Mechanism FIXED: `vp approve/reject/resume/status` CLI exist; Approval-1/2 hash-bound (`decide`/`require_approved`); `--wait-approvals` pauses + checkpoints (`pipeline.py` resume flow). **Residual (NF04):** `vp demo offline-e2e` defaults `auto_approve=True, by="owner"` (`cli.py:463`), signing the offline demo's gates without a human; `vp resume` defaults `False` (`cli.py:362`). No spending enabled by this (offline fakes; real calls need F02 run-approval + `allow_listed`) — but `STATUS.md:34` ("Auto-approval is NOT the default") is imprecise. |
| F09 | Caption `ASS` markup bleed (`\k0`) | HIGH | ✅ | `\p`/escaping fixed, visible text, safe styles. `test_f09` (real ffmpeg). |
| F10 | Grounded research marks unsupported on no evidence | HIGH | ✅ | Research fail-closed (403/HTML rejection, URL-encoding, empty evidence) in metadata path. `test_f10`. |
| F11 | Remote GPU: default token, path traversal, `0.45*duration` formula | HIGH | ✅ | `_safe_path` segment allowlist + `is_relative_to` containment (4 sites); no default token; `gpu_seconds` measured. `test_f11`. Break-test: blanking `_safe_path` → `POST /jobs{job_id=".."}` returns **202** not 400 (test fails). |
| F12 | ElevenLabs narrates JSON / 402 silenced | HIGH | ✅ | Sends plain text (no JSON/object), preserves SSML-safe text, surfaces 402. `test_f12`. |
| F13 | Policy QC fails open (checks only tenant table) | HIGH | ✅ | Fail-closed disclosure engine per asset kind (`stock/music/ai_image/avatar/owner_media`) → uncleared ⇒ `publishing_blocked` + rejected `disclosure_decision` (`pipeline.py:1343-1432`). `test_f13`. |
| F14 | Edit QC ignores anchors/treatments/safe area | HIGH | ✅ | Timeline-aware freeze QC: intentional stills from `timeline_ref` tolerated (0.25s boundary); only unintended freezes fail. `test_timeline_aware_freeze_qc` (both directions); wired in real path (`pipeline.py:1059`, `:1108` pass `timeline_ref`). Break-test: disabling intentional-interval matching → intentional-still test fails. |
| F15 | Logging redaction crashes (`re.error`), not wired, misses headers | MEDIUM | ✅ | `_redact` regex valid (no `re.error`); wired into structlog chain (`_redact_event_dict`, `observability.py:47`) + correlation ids (`pipeline.py:202-206`, `stages.py`); `_REDACT_KEYS` non-anchored → matches `xi-api-key`/`x-api-key`/`x-goog-api-key`/`Authorization` (`http.py:33`). `test_f15`. |
| F16 | Avatar benchmark hardcodes PASS / fake audio | MEDIUM | ✅ | Bench measures real timing / real WAV. `test_f16`. |
| F17 | Ledger double-counts; daily cap doesn't trip kill switch; no concurrency control | MEDIUM | ✅ | Single reserve+settle path; daily cap trips `kill_switch` in DB; `submit()` enforces before send. `test_f17` + concurrent-jobs (`test_addition1`). |
| F18 | Review edits dead end (no invalidation / no master QC) | MEDIUM | ✅ | Review edits invalidate Approval-2 hashes; master render followed by master QC. `test_f18`. |
| F19 | 9:16 centre-crops; no QC | MEDIUM | ✅ | Centre-crop reframing + 9:16 QC. `test_f19`. |
| F20 | 300s timeout hardcoded; 8m/20m times out | MEDIUM | ✅ (+NF06 note) | `timeout_s = min(5400.0, max(600.0, duration_s*4.0))` (`render_adapters.py:90`); 8m→1920s, 20m→4800s. `test_f20` asserts the **exact formula** (480s→1920.0). Break-test: hardcoded 300.0 → `Expected 1920.0 … got 300.0`. *(NF06 residual: no *real* 8/20-min FFmpeg render is ever executed in tests — `execute_plan`/`probe_or_raise` are mocked; the code is fixed but long-form physical scalability is untested.)* |
| F21 | Stock adapter bad licence; error bodies as video; no URL encoding | MEDIUM | ✅ | URL-encoding preserved (`%26`/`%23`); licence fail-closed. `test_f21`. |
| F22 | `owner_media_leaves_machine` always False, never read | MEDIUM | ✅ | Template declares `True` for external avatar (`avatar_template.py:52`); now **read** by `stages.py:111` and `render_adapters.py:649`. `test_f22`. |
| F23 | STATUS/ops docs misstate | MEDIUM | ✅ **+ residual doc** | `STATUS.md` corrected: 38 adapters (30 builtin + 8 external/mock), `vp quarantine list` implemented, `fake_evidence_review` in pipeline, golden 9:16 = 540×960 proxy. `test_f23`. *(Residual: STATUS still says 159 tests vs 177 actual; says "Auto-approval is NOT the default" while the demo command auto-approves; implies "all checks pass" while CI Format is red.)* |
| F24 | Cache never hits across jobs (`job_id` in key) | LOW | ✅ | Cache key tenant+brief scoped (canonical). `test_f24`. |
| F25 | Migration 0001 uses `create_all()` | LOW | ✅ | 0002 uses explicit introspection guard (`if col not in cols`) — idempotent up/down. `test_f25_*` + `0002_initial.py`. |
| F26 | Deletion traversal shallow; no row marking | LOW | ✅ | Recursive BFS traversal + `status='deleted'` row marking. `test_f26` + `storage.py`. |
| F27 | `docs/00-build-brief.md` edited (drift) | LOW | ✅ | Verbatim: matches parent `BUILD_BRIEF_video_pipeline.md`, SHA256 `c1379a5c…9164a`, stale line-16 (`Codex\video_pipeline`). `test_f27`. |
| F28 | (INFO) Baseline integrity holds | INFO | confirmed | `VP_NETWORK_POLICY=deny` default; external adapters non-runnable by policy; `vp demo offline-e2e` ~30s offline; approvals hash-bound; publish is `dry_run=True` (no live upload). *(Not every sub-claim was independently re-verified, e.g. "no secret in git history".)* |

---

## 3. Answering the four round-2 questions

**Q1 — Are the fixes real in the path a user runs (not just in the test's shape)?**
For the high-consequence controls: **yes**. The spend gate lives in `ProviderHTTPClient.request()`/`_assert_permitted`, which the real external-adapter path calls (adapters build the client via `_client()`; the ledger is resolved through `LedgerService.for_job(run_id)`, and the pipeline registers a per-job ledger at `pipeline.py:208`). QC gating lives in `pipeline.run()`/`_run_step8`. Approvals are hash-bound and CLI-driven. **However**, the *offline* e2e (`vp demo offline-e2e`) uses fakes, so a *live paid* call is only proven by the loopback `test_providers` + break-tests — not by a green e2e against a real provider (by design; live runs require owner run-approval + `allow_listed`).

**Q2 — Can the new tests fail? (tautology check.)**
**Yes, for the tested behavior.** Four independent mutation tests (the brief's recommended method), each re-derived (not copied):

1. **F02 kill switch:** disabled *both* points (`_assert_permitted` `http.py:345` AND `submit()` `service.py:148`) → `test_f02_kill_switch_blocks_paid_call` **fails (DID NOT RAISE)**. Disabling only one still passes ⇒ the check is duplicated before the wire (defense-in-depth). Companion budget/run_id tests still pass ⇒ independent controls.
2. **F14 freeze QC:** set intentional-interval matching to `[]` → `test_intentional_held_still_passes_qc` **fails** (`no_frozen_gaps=false`); "unintended freeze fails" still passes ⇒ non-tautological, both directions.
3. **F11 path traversal:** blanked `_safe_path` (allowlist + containment) → `POST /jobs{job_id=".."}` returns **202** not 400 → `test_f11` fails.
4. **F20 timeout:** hardcoded `300.0` → `test_f20` fails (`Expected 1920.0 … got 300.0`); the test asserts the exact formula ⇒ genuinely catches a hardcoded-timeout regression.

Caveat: I did **not** break-test every remediation test (e.g., F06/F16/F18/F19 timing/algorithmic assertions). The four above are representative of the spend/QC/security/timeout classes; the rest were verified by code review + the green suite.

**Q3 — What did the remediation break / leave broken?**
- Resolved: the `NEXT_DEV_TASK` `no_frozen_gaps` non-determinism — green across two orderings.
- Left incomplete (**partial fixes**, not regressions): **F02** (`consume_run_approval` never called ⇒ reusable token), **F07** (policy-QC failure still renders + exports the master to disk; only policy-QC among QC types doesn't halt the render), **F04** (adapters send a literal placeholder bearer, not the declared secret).
- **New defect:** `ruff format --check` red on fresh clone ⇒ CI Format step red (F23-class).
- Doc staleness in `STATUS.md` (159 vs 177; "auto-approval not default" imprecise for the demo command).

**Q4 — Verdict on "are all 28 findings fixed?"**
**No.** 22 fixed · 4 partially fixed (F02, F04, F07, F08) · F23 fixed-with-doc-residual · F28 holds · +1 new (format/CI red). The headline spend- and rights-gate *mechanisms* are real and tested, but three live-path gaps (token reuse, policy-QC render leak, placeholder auth) remain.

---

## 4. Recommendation (live spending)

Do **not** approve Milestone M4.5 (live provider spending) at `fef12bb` until:
1. **F02:** call `consume_run_approval()` after a settled paid call (one-time-use), with an integration test asserting reuse is rejected.
2. **F07:** add `publishing_blocked` to the `qc_failures` raise-path (or gate `_run_step9_to_11` on `!publishing_blocked`) **before** master render.
3. **F04:** inject the declared `VP_SECRET_<adapter>` as the bearer (replace the literal placeholder).
4. (Process) **Fix `ruff format --check .`** so a fresh clone passes CI's Format step.

The spend *ceiling* (deny-by-default network, kill switch, per-run ledger budget, run-approval presence + `expires_at`, allow-listed host check) is sound and verified; the offline demo is safe. Items 1–3 are what a real paid run would need.

---

## 5. Reconciliation with the prior round-2 report

A prior `EVALUATION_REPORT.md` occupied this folder at the same commit `fef12bb`. I did **not** accept its narrative; I traced each claim myself in the clone:

- **Agreed (independently confirmed):** NF01 (`consume_run_approval` defined, never called), NF02 (policy QC fail → Approval-2 rejected but master still renders at `pipeline.py:1042`/`650`; `test_f07` only forces *technical* QC), NF04 (`vp demo offline-e2e` defaults `auto_approve=True`; identity is `"owner"`, not `"cli:auto"`), NF05 (literal `Bearer <from-secret-store>` at external.py:125/692/819/880). My initial pass missed these.
- **Disagreed (prior wrong):** NF03 — the prior claims a *committed* `run_approvals/job_eval.json`; `git ls-files run_approvals` is empty and the clean clone has no such dir (it was a dirty-tree false positive). And "formatting clean" is false (`ruff format --check` fails, 15 files).

Lesson (which the prior got right and I initially missed): the verification suite mostly exercises the spend/QA/auth path **in isolation or via loopback mocks**, not end-to-end against a live provider — so the tautology check (Q2) and tracing the real path (Q1) are what actually matter, and they expose F02/F07/F04's incompleteness.

---

## 6. Evidence index (`evaluation_round2/evidence/`)

- `run2_pytest.txt`, `rev_full_pytest.txt` — fresh-clone suite, 177 passed (default + reversed order).
- `count_collected.txt` — `pytest --collect -q` per-file counts (sum 177).
- `run_mypy.txt` — `Success: no issues found in 66 source files`.
- `run_ruff.txt` — `All checks passed!`.
- `run_alembic.txt` — `0001 → 0002` clean.
- `run_format_full.txt` — `ruff format --check .` red, 15 files + diffs (ruff 0.16.8).
- `breaktest_f11.txt` — F11 after guard blanked: 202 vs 400.
- (F02/F14/F20 break-test outputs were captured inline during the session; the F20 failure asserts the exact timeout formula `1920.0`.)
- `gitfiles.txt` — `git ls-files` of the clean clone (no `*approval*`/`run_approvals` entries → F03 verified fixed).
