# Proposal: client clips and the rhythm check

Editing lead, 28 December 2026. **Decided by the owner on 28 December: any length. Built in https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/79.**

## The problem
A client may put an own clip at an exact second. It fills the picture and hides our cuts under it. The rhythm check then counts the client's choice as our fault. The planner does not know the clips either.

I calculated 60 made-up news videos of about one minute, each with one full-picture clip without a cut of its own:

| Client clip | Stopped today | Stopped if only the check leaves out the clip |
|---|---|---|
| 3 s, at the start | 0 of 60 | 4 of 60 |
| 3 s or 6 s, in the middle | 3 of 60 | 3 of 60 |
| 6 s, at the start | **60 of 60** | 5 of 60 |
| 10 s, in the middle | **60 of 60** | 5 of 60 |
| 20 s, in the middle | **60 of 60** | 13 of 60 |
| 10 s, at the start | **60 of 60** | 25 of 60 |
| 20 s, at the start | **60 of 60** | 46 of 60 |

Two things follow:
- **It is not only about 8 seconds.** At the start, a clip longer than 3.5 s is already stopped.
- **Changing the check alone is not enough.** The cuts left around the clip can still be too even or come too late. The video would be stopped at the end, after it is paid.

## What I propose
**The client's seconds do not count. Everything around them counts, as strictly as today.** That is the coordinator's view, plus the planner.

1. **The check leaves the clip's seconds out,** as if they were cut from the film. The picture before and the picture after are judged separately: nothing of ours stays unchanged longer than 8 s, and the pace is measured on our shots only. If the clip is at the start, our own first change must come within 3.5 s after it.
2. **The planner knows the clips before it cuts,** and uses the same calculation. It places our cuts around the clip, not under it. This also saves footage that nobody would see.
3. **Only clips that fill the picture are left out.** Beside a small window (picture in picture) our cuts stay visible, so everything counts as today.
4. **Only real client clips** with their own mark in the timeline. Our footage can never use this.

**What stays:** black picture, sound, loudness, exact second and "no clip twice" are checked in the client's seconds too. A clip that freezes is still stopped, because that is usually a broken file. A photo held on purpose is already allowed.

## Limits I suggest
- No upper limit for the length. The client chose it.
- If client clips fill more than half of the video, approval 2 shows a note. It does not stop the run.
- A clip without an end time keeps playing 3 s.

## How we will know that it works
- The same 60 videos in every style: with clips of 3 to 20 s, at the start, in the middle and at the end, **none** is stopped.
- A picture of ours that stays 9 s beside a client clip is still stopped.
- The four December videos stay flagged.
- One rendered film with a 10 s clip, measured from the file.

## Work
`media/rhythm.py`, `recipes.py`, `render_adapters.py` and a small part of `edit_adapters.py`. The planner and the check already get the clips. Only the real length of a clip without an end time is missing for the planner: one line in `pipeline.py`, when it is my turn. One small pull request, $0.

## Decision needed
**Owner:** may a client's own clip be as long as the client wants, without counting against our pace? I recommend yes.
