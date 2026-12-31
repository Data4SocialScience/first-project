# Report: presenter plan

26 December 2026, Presenter lead. Planning only: no code changed, nothing installed, nothing spent.

## Done
- `plans\RESEARCH_presenter.md`: models, tools, licences and prices.
- `plans\PLAN_presenter.md`: the recommended plan, tests, cost, risks and decisions.
- `roles\presenter\HANDOVER.md`: enough to continue without this chat.

## Main findings
1. **A newer lip model, TBDub, may replace LatentSync.** Free for commercial use, no InsightFace, about 5 times faster according to its makers. Not proven in Urdu, so one blind test decides.
2. **InsightFace can be replaced** by Google's MediaPipe, also if we keep LatentSync and LivePortrait.
3. **The limit of one paid part per video is our own design.** Each 45-second part is a separate job with its own $1.80 approval. One job for the whole video solves it, with either model.
4. **Today we pay for lips nobody sees:** a mixed video gets lips for the whole voice track.
5. **The photo code in the pipeline today moves only the lips on a frozen picture.** It avoids the public service, but it will not look believable.
6. **The December double face** was at 10.0 to 10.4 s; the engine joins pieces at 10.24 s. Likely the cause, not proven.

## Proof
- Read in the engine: `contract.py` (45 s limit, 256-frame pieces), `hf_worker.py` (each piece starts fresh, unpacks `buffalo_l`), and LatentSync's `face_detector.py` in the archive.
- Read in the pipeline: `lipsync_batch.py` (180 cents per part), `lipsync_photo.py`, `pipeline.py` from line 1756.
- Read in TBDub's own code: MediaPipe face finding, and pieces that overlap by 5 frames.
- Looked at still frames of the 20.7-second photo demo.
- Prices come from the official pages of fal.ai, WaveSpeed, Hugging Face and RunPod.

## Not tested or not seen
- No model was run. Quality, Urdu and speed of TBDub are claims by its makers (38 clips, 3 raters). My cost table is an estimate.
- The December Urdu clip is not on this PC, so I worked from the written review.
- I did not watch the comparison videos of the models.
- I read licence texts and labels as a non-lawyer. The MediaPipe licence is confirmed for its main part, not for every part of the bundle.
- When I looked, no other lead had a plan file yet. The fit with Editing and Voice is not checked.

## Questions for the owner
The five decisions at the end of the plan. The first two matter most: is "set up a presenter once, then reuse" right, and may test 1 cost up to $3.00 once #49 is merged?

## Follow-ups outside my task
- `config/experiment.json` in the engine and `AGENTS.md` still contain paths of the other Windows user.
- The Hugging Face tool and login are missing in this Windows account. Needed before test 1.
