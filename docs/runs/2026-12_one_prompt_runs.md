# One-prompt runs — December 2026

This is a sanitised summary of the local one-prompt runs. Run folders, approval files, provider responses, downloaded clips and rendered media stay outside Git. The amounts below are local ledger estimates, not invoice reconciliation.

The 14–15 December runs traced the remaining one-prompt stops from stock selection through shot planning and preview. Early marketing runs used `task15_news` pacing; later marketing runs use `task16_news`. The 15 December coffee run reached both owner gates and delivered a private dry-run master, The owner approved it at Approval 2 but judged the footage below the quality wanted. The fixes from these runs are split across the branches `pr/one-prompt-operator-ux`, `pr/stock-sources-and-paid-calls` and `pr/plan-to-preview-fit`.

- 14 Dec `job_c5be0b0c2e32` marketing "raaz secret manager", 45s, task15_news: stopped in stock, `No relevant moving stock for scene scene_2 (multiple device screens)`. 6¢.
- 14 Dec `job_ffdcb7b469ab` marketing "Raaz secrets manager": stopped in stock when a Pixabay download closed early (`RemoteProtocolError ... received 536576 bytes, expected 1569842`). Led to download retry and title-card fallback. 12¢.
- 14 Dec `job_e027818b622b` same topic: stopped in stock `No stock match for scenes scene_4, scene_5, scene_6`; brief claims showed NO SOURCE. Led to the FROM BRIEF label, Openverse and owner media. 11¢.
- 15 Dec `job_ef2ef89fa2ff` marketing "Hunza Valley": stopped at shot planning, `Shot planner response could not be parsed into scenes` (empty context/shot sizes). 5¢.
- 15 Dec `job_38b685d362e2` same topic: stopped at shot planning again. Root cause: task15_news pacing 3-4s makes beats 10-11s, which cannot cut about 45s. Marketing now uses task16_news (2-6s). 6¢.
- 15 Dec `job_62e9f2b30037` marketing "Better coffee at home", 45s, task16_news, gpt-4o, cap $1.00: Approval 1 with 6 claims from the brief; stock 15 files; narration first refused by ElevenLabs HTTP 402 `paid_plan_required` (library voice on a free plan), the ledger wrongly charged 20¢ for it and replayed the refusal on resume (fixed in PR B); after the plan upgrade narration was 38.4s vs 45s target and the edit plan had no legal cut (fixed in PR C); timeline stopped on off-size stock (now a warning); preview failed audio/video length and a preview-only freeze (fixed in PR C). Approval 2 granted by the owner; delivered as a dry run, 1920x1080 master 38.4s, all QC passed with warnings. Ledger 62¢ (OpenAI 34¢, ElevenLabs 28¢ of which 20¢ was the refused call). Owner verdict: footage quality not good enough — mostly coffee beans and boiling water, one kettle on a campfire.

Findings:

- The shot-plan repair matched subjects by shared words, so "coffee beans" replaced gpt-4o's barista/kitchen scale/home setup subjects (to fix next).
- Only the first search query is reviewed.
- Pixabay tags (egg, campfire) are not used to reject clips.
- Vision accepts score 7 ("present but generic").
- `test_addition2_real_provider_settlement` fails only in large batches (shared `_SUBMITTED_CALLS` state).
