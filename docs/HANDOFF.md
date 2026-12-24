# Development handoff

The reference real run is `job_8414348dd4c7` at `3dba9d5`. It produced an 83.44-second 1920×1080 master, a 1080×1920 vertical version, and an Urdu `.srt`, with word-timed RTL ASS captions. Across all real jobs, the local ledger recorded an estimated $0.25. These are local dry-run deliverables; publication was not tested in this run. The source report and media remain in the owner's separate run folder and are not part of this repository.

The private Release assets and per-job manifests are documented in [Private run media](MEDIA.md).

## What works

The real pipeline performed multi-query research, generated an outline and grounded Urdu script, reviewed evidence and the script, planned stock shots, and passed Approval 1. It selected Pixabay stock automatically with subject ranking and thumbnail image scores, generated ElevenLabs narration, compiled and rendered the edit, ran technical/edit/policy QC, passed Approval 2 after a rejected preview was revised, and exported both video formats and subtitles. QC alone did not catch every visual defect: dense frame review found unrelated ruins, and final frame review found a font-path error that clipped vertical captions. Both were corrected; the delivered files are the `_fontfixed` outputs in the private run folder.

## Running a real job

Use Python 3.12 and `uv sync --locked`. Supply `OLLAMA_API_KEY`, `ELEVENLABS_API_KEY`, `PIXABAY_API_KEY`, `VP_NETWORK_POLICY=allow_listed`, and `VP_DATABASE_URL` in the local environment. Never place values in a brief or commit. The profile is `config/profiles/ollama_cloud_elevenlabs_pixabay.yaml`; example briefs are under `config/briefs/` and the owner's run folder. For Urdu news, set `audience_region: Pakistan`, `target_overrides.urdu_chars_per_second: 16.0`, and `strict_checks: true`.

From the run checkout, create a job with `uv run vp run <brief.yaml>`. Before provider calls, create its local `run_approvals/<job>.json` with the provider, USD cap in minor units, purpose and human approver. Keep that file outside Git. Continue with `uv run vp resume <job>`. Inspect the complete gate output with `uv run vp approvals show <job> approval1`; approve only after checking evidence, script, length, language and stock-only coverage using `uv run vp approve <job> approval1 --by <owner>`. Resume, inspect the preview, QC and dense frames, then show and approve `approval2` only if all checks pass. Resume again to export. A rejected preview can be revised with `uv run vp resume <job> --retry-edit`; the new timeline needs a new Approval 2. See `docs/RUNBOOK.md` and `docs/RUN_APPROVALS.md` for operational details.

## Development work still needed

- Make news grounding and date extraction dependable: confirmed article dates, full-context claims, stronger source diversity and independent editorial checks. Most final factual claims rely on one source; the final script does not explicitly explain the Pakistan impact despite the audience-region input. Outline coverage and spoken-style rubric scoring need stronger enforcement. The conjunction fix applies going forward; this frozen script's original claim map retains some fragments from its earlier generation.
- Build proper media-aware selection: subject coverage, full source-range motion checks, persistent 24-hour search caching, actual video/thumbnail review, supplier synthetic-content labels, licence handling and content-level dedup/reuse accounting. The new score parser and stricter exclusions fix this run, but model scores alone are not a production editorial review.
- Add real pixel-based caption/reframe QC and listening/alignment review. Technical QC missed clipped captions and the wrong font directory; final human-equivalent visual inspection was essential. Validate font packaging through the actual adapter, not only direct sample rendering.
- Consolidate resumable execution, immutable revision and approval lifecycles. Status still displays a stale earlier failure after successful delivery; fix that presentation while preserving failure history. The local font-corrected render report is authoritative for the delivered `_fontfixed` files.
- Reconcile ledger estimates against provider usage and invoices, persist paid-repeat memory, and strengthen retry/integration coverage before unattended regular production. Keep uploads disabled until that work is reviewed.

A paid call whose outcome is unknown (recorded SUBMITTED, answer never saved) is refused in every later process and settled by the operator with `vp ledger unknown` / `vp ledger settle`. The ledger records Ollama as $0 and converts ElevenLabs units at a fixed rate, rather than reconciling provider invoices. The YouTube uploader treats a `308` response without `Range` as received and does not refresh the access token during long uploads. Job records are one file per job (`.vp_jobs/<job_id>.json`, written atomically); tests keep theirs in a temporary folder (`VP_JOBS_REGISTRY_DIR`) and never touch real ones. Publication dates can be unknown or inferred only from URLs, and status can show an old failure after successful delivery.

## Owner guides

- [Script storytelling guide](guides/SCRIPT_STORYTELLING_GUIDE.md)
- [Visual editing task](guides/VISUAL_EDITING_TASK.md)

Do not weaken run approvals, spending caps, the two human gates, network policy, key redaction, or refusal to upload test-mode jobs.

## Changes after the reference run

Commit `2c9c054` ("Implement precise sentence-level visual stories and unique Pixabay sources") is newer than the reference run `job_8414348dd4c7` at `3dba9d5` and **has not been verified by a real run**. It added sentence-level visual intents from the editable `config/style_guides/visual_news.md` through shot planning, preview review, timelines and Approval 2. Pixabay video/photo searches use the same key and allowed hosts, with bounded searches and 24-hour caching. Strict preview review rejects visual scores below 8, subject confusions and wrong shot sizes. Photo fallback uses a fixed pan; number cards quote sourced script text; maps require an owner-supplied path. Timeline and edit QC keep original source identity, and only an explicit owner curation override permits repeat footage, which Approval 2 flags. Unfillable coverage fails before narration.
