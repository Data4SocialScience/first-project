# Coordinator's check of the five plans (26 December 2026)

Checked: `PLAN_script.md`, `PLAN_voice.md`, `PLAN_visuals.md`, `PLAN_presenter.md`,
`PLAN_editing.md`, their five `RESEARCH_*.md` files and the five lead reports.

**Corrected 27 Dec:** claims 9 and 10 were first marked false here, from search summaries. The pages themselves show the leads were right. `gpt-4o` is used by 6 stages, not 7. The owner has parked the `gpt-4o` and ElevenLabs voice questions (`DECISIONS.md`).

**This is a check, not a rewrite.** Concerns go back to the lead who owns the area.
The owner approves every plan.

**Verdict: all five are worth approving, after the concerns in section 3 are
answered.** They are honest about what was not tested, they recommend before they
explain, and — the part that mattered most — **they fit together.** None of them
asks another area for something that area does not give.

Nothing was built. No money was spent. No code was changed.

---

## 1. Claims checked against the real thing

| # | Claim | Status | Evidence |
|---|---|---|---|
| 1 | Script: the fact check never compares the script with the source | **VERIFIED** | `src/vp/source_gate.py:165`, the code's own comment: "This does not compare script text…". The lead also ran it offline: "Harvard proved that homework cures anxiety" came back *supported* |
| 2 | `gpt-4o` is switched off on 14 January 2027, and the live profile uses it for every text step | **VERIFIED** | OpenAI's deprecations page gives 14 Jan 2027, replacement `gpt-6-luna`. `config/profiles/openai_elevenlabs_pixabay.yaml` uses `gpt-4o` for research, evidence review, script writing, script review, shot planning and metadata — **6 stages** |
| 3 | Urdu is about 16 characters a second, not the configured 12 | **VERIFIED** | `config/targets.yaml:54` says `urdu_chars_per_second: 12.0` and names its source as `art_9aaf11e2ff6a` — the file the Voice lead identifies as the **offline test tone**, not a voice. Four real recordings give 15.5 to 16.1. Script and Voice measured this separately and agree |
| 4 | A wrong rate makes a strict run stop **after** the voice is paid for | **VERIFIED** | `src/vp/pipeline.py`, check B2, compares the measured rate with the configured one after synthesis |
| 5 | Today a mixed video pays for lips nobody sees | **VERIFIED (by reading)** | `pipeline.py` ~1756 passes the whole `narration_ref` into `AvatarRequest` |
| 6 | TBDub is real, Apache 2.0, no InsightFace | **VERIFIED** | `github.com/TaoLiveAIGC/TBDub`, paper 2609.06144, from Alibaba/Taobao. Its parent X-Dub (`KlingAIResearch/X-Dub`, Apache 2.0) also checks out |
| 7 | ElevenLabs v4 exists, supports Urdu, costs $0.08 per 1,000 characters | **VERIFIED** | Official pricing page. **v4 Turbo is $0.04** — the plan does not mention it |
| 8 | HyperFrames is Apache 2.0 and renders HTML to video | **VERIFIED** | `github.com/heygen-com/hyperframes`, Apache 2.0, Puppeteer + FFmpeg |
| 9 | Coverr allows use in a SaaS | **VERIFIED (27 Dec)** | `api.coverr.co/docs`: "You can use the videos in commercial products, such as SaaS apps... on every tier". No competing library; the free tier needs a credit |
| 10 | LivePortrait is at `github.com/KlingAIResearch/LivePortrait` | **VERIFIED (27 Dec)** | GitHub redirects the old `KwaiVGI` address there; same repository id |
| 11 | Editing: a complete 83-second Urdu 9:16 video with correct captions is in the archive | **VERIFIED** | `archive\vp_run\objects\tenant_default\art_0ebdea12a693.mp4`, 1080x1920, 83.44 s, with audio, 25 Oct. I looked at the frames: the Urdu joins correctly and reads properly. **The 24 December review's "no finished video in 9:16" is wrong.** It was never scored by the owner, so "no owner-approved Urdu video" still stands |

**Not checked by me:** the 21-of-35 shot count, the client clip landing at 0:00,
the three December videos cut at the same seconds, and every cost table. These are
measurements on December runs; they are evidence, and re-measuring them is work for
the build, not for this check.

## 2. Do the plans fit together?

**Yes, and better than expected.** The five were written at the same time, largely
blind to each other, and still agree on the thing that matters most.

- **Order of work.** Script → voice → Editing's cut plan → footage and lips →
  final edit. Visuals, Editing, Presenter and Voice all state this order
  independently. It reverses today's order, where footage is chosen before the
  voice exists. All four give the same reason.
- **Script → Voice.** Script delivers segments with fixed ids, tone, stressed
  words, English marked, digits left as digits. That is exactly Voice's list.
  Voice delivers the chosen voice's measured speed before writing starts. That is
  exactly Script's one hard requirement. **Matched.**
- **Voice → Editing and Presenter.** One WAV, per-word times with no zero lengths,
  a list of real pauses, safe join points. Both consumers asked for precisely
  that. **Matched.**
- **Script → Visuals.** Script stops writing search words; Visuals takes them over
  and asks instead for meaning, named people and places, and mood. **Matched, and
  it removes a job nobody did well.**
- **Visuals ↔ Editing.** Picture ideas before the cut plan, one checked file per
  shot afterwards with the best start second, subject position and two spares; a
  replaced shot keeps its start and end. **Matched.**
- **Presenter ↔ Editing.** Presenter needs exact times after the voice and before
  lips; Editing gives them and accepts moving a cut by at most 0.5 s afterwards.
  Presenter asks for 25 pictures per second on presenter videos; **Editing agrees
  in writing.** The pipeline renders 30 today and no step owns that change.
- **The one protected check.** Visuals and Editing independently ask to drop the
  "wide, medium, close in every beat" rule (`visual_beat_order`). Same question,
  one answer needed.

**Three seams that do not line up yet.**

1. **Segment length.** Script writes break points every 40 s, citing Voice. Voice
   asks Script to move from 45 s to 40 s — reading an older draft — while itself
   allowing presenter parts of 45 s. One number is needed, not three.
2. **Four shared files have no owner.** `pipeline.py` is wanted by all five;
   each says "one lead at a time" and none says who goes first.
   `contracts/capabilities.py` is wanted by four (Script, Voice, Visuals,
   Presenter) and `ledger/estimate.py` by three (Script, Voice, Visuals).
   **Only `pipeline.py` and `visual_story.py` were noticed; the other two were
   not.**
3. **Presenter checked nothing against anyone.** Its report says so plainly: no
   other plan existed when it looked. Voice and Visuals did check. I have done
   Presenter's comparison above and found no conflict, but the lead has not.

## 3. Questions for the leads (not sent yet)

**Visuals.** Nothing open. Pixabay and Pexels still need written answers, as the plan itself says.

**Presenter.** Please compare your plan with the Editing and Voice plans, which now exist. The 25-versus-30 pictures per second change needs a
step and an owner.

**Voice.** v4 **Turbo** is half the price of v4 ($0.04 against $0.08 per 1,000
characters) and the plan does not say whether it was considered or rejected — at
roughly 9 cents a minute this is small, but it is the sort of thing the blind test
could answer for free. Separately: the plan says parts of at most 40 s and
presenter parts of at most 45 s, and asks Script for 40. Which is it?

**Script.** The hard stop for a one-minute video is $0.60, more than half of the $1.00. What can be done for short videos? See section 4.

**Editing.** Nothing to send back. The before/after test in step 4 costs nothing
and needs no other area, which makes it the cheapest honest signal we can get.

## 4. The money does not add up, and nobody owns the total

Each lead set its own hard stop. Added up for a **one-minute** video:

| Stage | Expected | Hard stop |
|---|---|---|
| Script | $0.31 | $0.60 |
| Voice | $0.09 | — none stated |
| Visuals | $0.30 to $0.53 | $0.50 |
| Editing, director | $0.02 to $0.05 | — none stated |
| Editing, music | $0.20 at 500 videos a month, **$2.00 at 50** | — none stated |
| **Total, best case** | **$0.92** | |
| **Total, worst case** | **$1.18**. Both totals include $0.20 for music; with music at $2.00 they are $2.72 and $2.98 | **$1.39** |

- **Short videos break the target.** Research costs the same for 30 seconds as for
  3 minutes. Script and Visuals both say so; neither can fix it alone.
- **A 3-minute video fits** at roughly $0.66 to $0.89 a minute.
- **The presenter target is safe.** TBDub about $0.25 a presenter-minute,
  LatentSync about $0.50 — both under $1.00, and TBDub reaches the long-term
  $0.60.
- **Music is the single biggest unbudgeted item** and only appears in one plan.
- **The stage hard stops sum to more than the product target.** That is not a
  mistake in any one plan; it is the gap between five plans and one budget.

**The paid test budgets add up to $35** (corrected 27 Dec, first written as $45) (Script $10, Visuals $10, Presenter
$10, Voice $4, Editing $1) against a **shared $4.00 a day**. That is at least
nine days during which nothing else may run. The order they run in is now a
scheduling decision, not a technical one.

## 5. What the plans do not cover

- **LatentSync's weights (OpenRAIL++) carry a forbidden-use list we must pass on
  to clients.** That is a client-contract obligation. No lead owns it; it belongs
  to App or Release.
- **The hidden test sets are mine to write** — 12 briefs for Script, 10 topics for
  Visuals, 10 scripts for Editing, 3 for Presenter, 10 for Voice. Whether these
  are one shared set or five separate ones changes the cost a great deal.
- **Voice cost is booked at $0.30 per 1,000 characters when the real price is
  $0.08.** Until Voice's step 1 lands, the spend caps from #49 will refuse runs
  over money that would never have been spent.

## 6. Checkpoints

The plans together imply: **approval 1** (script, now with the picture ideas
beside it), **approval 2** (finished video, with a page showing every phrase and
its picture), and **a one-time presenter set-up approval per person**, not per
video. No plan adds a per-video checkpoint. This answers the open question 8b in
the handover and should be confirmed rather than left open.
