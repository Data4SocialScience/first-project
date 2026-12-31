## What this adds
A second package, `presenter_jobs`, beside the unchanged `lipsync` route.

- **One GPU job for many appearances** of one presenter, so the models load once.
- **Three models**: TBDub and LatentSync 1.6 for lips, LivePortrait for a photo. **No InsightFace** in any of them; MediaPipe finds the face.
- **Free set-up on the PC**: check a video or photo in plain words, make the base clip, cut exact picture and voice.
- **Blind A/B package** for the owner's score, and a measurement of a darker box around the face.

## Safety
- A mark is written before a job is sent. While it exists the code only looks for the job; it cannot send. Tested with a power cut before and after sending and with a lost answer.
- No upload without a confirmed consent record for every face and voice file; checked again right before the start.
- The owner's amount must cover the highest possible cost of exactly this plan.
- The proven route is not changed. One old test lists the package names; the new name was added to that exact list.

## Proof
- `274 passed` for the whole suite on Windows, with `LIPSYNC_TEST_FFMPEG_DIR` pointing to FFmpeg on this PC. Without that setting 42 old tests fail here, on main too. After that run only two packages were added to the `test` extra in `pyproject.toml`.
- LivePortrait made 12 pictures of its maker's sample photo on the PC, without InsightFace.
- TBDub's and LatentSync's real code ran through this job on the PC with a stand-in for the GPU model: right length, right place, no shift.

## Not tested
**Nothing has run on a GPU or at Hugging Face.** No paid call, upload or login was made. Speeds and costs are estimates. CI does not start (GitHub billing).

The pipeline side is a separate pull request in `content-engine-video-pipeline`; merge this one first.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
