# Plan: visuals

Visuals lead, 27 December 2026. Version 2, in line with the owner's decisions. Sources, links and evidence: `RESEARCH_visuals.md`.

## Decided by the owner, 27 December
- **AI-made still pictures are used from test video 3 on (owner, 31 Dec 2026)**: first for pictures 1 to 3, then where no found picture shows what is said; low-cost models only, with a fixed limit per video. AI-made moving video: still not now. (Before: only B-roll.) The system must be able to add them later without a rebuild.
- **Real photos with gentle movement are allowed, only when no suitable clip exists.**
- **Test A comes first, at most $2.50** (raised from $1.00 on 28 December; it runs through OpenRouter). The owner checks the 35 labels. Tests B and C are not approved.
- **Libraries: Pixabay and Coverr now.** The owner makes the free Coverr key. Nothing is bought. The messages to the libraries are the owner's own matter (decision 17).
- **"Wide, medium, close" goes,** only in the change that adds the new measurements (Editing). "No clip twice" stays.

## The way after Test A (28 December)
**Nobody looks at the test videos, so the system must answer its own doubts.** One model may not approve a picture alone. So the work is split by what each side does well:
- **One look at the whole script** sets place, light and mood, and gives three picture ideas per shot.
- **Clips compete on the spoken words.** Free clips are plenty, so we take a strong one or look further.
- **Two different looks must agree.** The comparison judges words, light and mood. The checker, blind for the search word, looks for mistakes. One more look at all pictures finds those that do not belong to the same film.
- **When one of them doubts, the system looks further:** the next clip, new ideas that know why the last one failed, an idea that already fits the same words, then a calm shot of the video's world.
- **A picture against its words is never shown.** If more than a quarter of the shots stay doubtful, the run stops before the voice is paid.
- For real videos the owner still sees the preview, with the doubtful shots marked.

Built in [pull request 84](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/84), inside today's picture step, so that every route has it at once. It covers steps 2, 3 and part of 6 below.

**Since then (28 December, second part, pull request 96, in main):** a last look at the edit with the words that are really spoken over each picture; a photo after every clip idea; no clip from the client's last twelve videos; Coverr connected, still off. **Next:** the free trial of only the picture step, then Coverr on. **Later:** the client's own clips by meaning (no test video has any), and the two questions about covered text and faces, which need their own small test.

## What I recommend
**Rebuild the picture step around one question: "Does this picture fit the words being spoken right now?"** Choose pictures for each spoken phrase, search several libraries, and let a strict checker look at the exact seconds we will use. When no clip fits, try other ideas, then a real photo, then a longer neighbour. Then check the finished video once more.

**The code is the first problem, the library the second.** In the three newest videos only **20 of 35 shots fit their words (57%)**. This is the owner's own count of 27 December (14 do not fit, 1 unsure). The system had called two of these videos "15/15 good". Pixabay shows basil on a sunny windowsill among its first results for "basil pot"; our system used Pixabay and chose a cactus. The libraries do have real gaps: South Asian families and homes, exact things, and events.

**Why bad shots pass today**
1. The checker asks "is the search word in the picture?", not "does it fit the sentence?". A hot spring does show "boiling water".
2. If nothing is found, the search word is replaced, and the checker then uses the new word. In the walking video "clothing" was such a word, which probably let the boxing glove in.
3. Pictures are chosen for a block of text before the voice exists, so words and pictures drift apart.
4. Nobody looks at the finished video.

## How it works

| Step | What happens |
|---|---|
| 1. World of the video | Once per video: where, who, season, light, mood. Example: "a home in Lahore, a mother and a son of about 9, evening". No more snow in a sunny video |
| 2. Picture ideas | For every phrase: what must be seen, what would be wrong, and three different ideas. If the words name a thing, show it. If they are abstract, show a person in that situation |
| 3. Time | After the voice, Editing sets the start and end of each shot. The words spoken in that time belong to the shot |
| 4. Search | The client's own clips first, then Pixabay and Coverr together, by meaning; tags only help to sort. Openverse for free photos of real places. **For every picture we also save whether it is known to show a named person or place, and how we know** (see below) |
| 5. Check | The checker first describes the picture **without knowing the words**. Then it answers yes/no questions: Is the needed thing there? Right action, place, season? Does anything contradict the words? Is a brand or text visible? Does it look AI-made? It sees the start, middle and end of **the seconds we use**, in the final 16:9 or 9:16 cut |
| 6. Nothing fits | Try the other picture ideas, then a real photo with gentle movement, checked the same way. See below |
| 7. Final check | On the preview, a **model from a different company** looks at every shot with its real words. Only failed shots are replaced, at most two rounds. Two more questions in the same look: **"Is text covered or unreadable?"** and **"Is a face covered?"** (see below) |

**When nothing fits, in this order:**
1. The two other picture ideas for the same phrase. The question for the checker stays the same; only the search changes.
2. A real photo with gentle movement.
3. The neighbouring picture stays longer, if the checker says that it fits these words too.
4. The presenter is shown, if the video has one, or Editing makes a graphic when there is a number or a list.
5. The best weak but harmless shot, **clearly marked for the person** at approval 2.

A text card is never used as filler. A shot that contradicts its words blocks the video. **A clip never passes because the search word was replaced.**

**What the person sees, with no extra checkpoint:** the picture ideas together with the script (approval 1), and one page with every phrase, its picture, source and two checked spares (approval 2).

**AI pictures (decided on 31 Dec 2026: from test video 3 on).** Every picture goes through the same check, whatever its source. "Make a picture" can be added as one more source between steps 2 and 3 of the list above, without a rebuild. The limits then: never real events, named people, named places or proof of a claim; never in news; always declared; only if the client allows it. Until then the choice is fixed to "real footage only", and clips that Coverr marks as AI-made are left out.

**Client clips** are cut into shots, described once and found by meaning. A clip with a chosen time (5 s at 1:34) always goes exactly there. No library key is needed when the client's media covers everything.

**9:16:** vertical clips first, and a wide clip is cropped only if the checker still sees the important part.

**Known person or place** (asked by Editing, for name labels). A name over a stranger is a false claim, so the normal answer is "not known", and then there is no label.
- **It counts as known only if** the client named the person or place in this clip, or the source's own title or description says that the picture shows them. We save the name, how we know it, and the exact words with the link.
- **It never counts:** an AI's guess, our search word, or library tags.
- **A name in the text is not enough.** "A protest against X" does not show X. If it is not clear, it is not known. An AI may only take a name away, never add one.
- **A client's name for a long clip** counts only for the part where that person or place is seen. If this is not clear, the client is asked or there is no label.
- **The name belongs to the file.** If a shot is replaced, the old name goes with it, and Editing must remove the label.
- At approval 2 the person sees each name next to the source's words.

**Covered text and faces** (asked by Editing, so that it needs no separate critic).
- The final check looks at the real preview, with captions and texts. Start, middle and end of a shot can miss a text that is shown only briefly, so it gets **one extra picture for each text on screen**. Editing gives the times.
- A covered text or face is not a wrong picture. The shot stays, and **Editing moves or removes the text**. This counts in the same two rounds.
- What still fails after that is marked for the person at approval 2. No answer counts as "not checked", never as "fine".
- Test A does not test these two questions. They need their own small test with good and bad examples before we trust them.

**What the owner's answers teach us (27 December):**
- **Light and mood count.** Dim sun for "bright sunlight" and a gloomy, snowy evening for "daylight" do not fit.
- **Related is not enough.** Garlic is not "homegrown herbs", and a cup alone does not show "technique".
- **A good mood does not replace the right action.** The owner first accepted the skateboard for "a refreshing walk", then decided: reject it.
- **Designed text can fit** if it is large, modern and asks the viewer something. A plain card as filler does not.

## What I took from others, and what I rejected
**Taken:** yes/no questions instead of one score (TIFA, VQAScore), describing client clips and searching by meaning (VideoAgent), pictures approved on one page (OpenMontage, idea only).

| Rejected | Why |
|---|---|
| A higher pass mark | Bad shots got high marks. The question is wrong, not the number |
| A similarity model that decides alone | It mixes up related things, such as hot spring and hot water |
| Everything AI-made | $1.80 to $4.20 a minute as video, artificial look, wrong for news. Now also decided by the owner |
| Only buying a better library | The old checker would choose badly there too |
| Lists of forbidden words | Never finished, and against our rules |
| Copying an open-source video maker | I found none that solves matching. In the code I read of the popular MoneyPrinterTurbo, no picture is ever compared with the words |

## How we will know that it works
1. **Test the checker first.** The owner has judged the 35 real shots. We add good pictures with wrong words, including near misses. The checker must reject **every** known bad shot from the reviewer's list and at least 95% of all bad ones, and may wrongly reject at most 15% of the good ones. If no model passes, we stop and rethink.
2. **Ten topics I have never seen** (Test B, not approved yet), chosen by the coordinator: half Urdu, half 9:16; news, explainer, marketing. Pictures only. **A person judges, not our checker.** The target stays at 9 of 10 shots that fit, none that contradicts, no brand, no filler card.
3. **Two finished videos** (Test C, not approved yet), 16:9 English and 9:16 Urdu, with an owner's score of 8/10 or more.

**What I expect without AI pictures (an estimate, not a measurement):** 8 to 9 of 10 on everyday topics; about 7 of 10 on South Asian homes and families, exact things and events. We can still show few wrong pictures there, but the price is **less variety**: pictures stay longer, and more shots are marked for the person. So we count both: how many shots fit, and how many had to be held longer, use a photo or be marked.

The final check stays on in every video, so we see it when quality drops.

## What I need, and what I give

| Area | I need | I give |
|---|---|---|
| Script | Per sentence: what the viewer must understand, real people and places named, mood | Script no longer writes search words |
| Voice | Start and end of every word | – |
| Editing | **After the voice: start, end and shape of every picture,** also for 4 to 5 windows. The time of every text on screen | One checked file per shot: best start second, place of the main subject, two spares, 1440p or 4K when available, **and the known person or place, or "not known"**. A replaced shot keeps its start and end. From the final check: which text or face is covered, and when |
| Presenter | List of presenter scenes | Cut-away shots, and one spare per presenter scene |
| Platform | One spending limit per video (Platform owns the total of $1.00 per finished minute) | Expected and highest cost |

**Order:** script and ideas, approval 1, voice, Editing's cut plan, pictures and lips, preview, final check, approval 2. **Editing and Presenter plan the same order.** Today stock comes before the paid voice, so that a missing clip wastes no money. That matters less now: the voice costs about 9 cents a minute, and there is almost always a next option.

## Steps

| # | Step | Main files | Paid? |
|---|---|---|---|
| 1 | **Measure:** test set, scoring tool, page for the owner. **Built, pull request #51** | new `tests/visual_eval/`, new `scripts/visual_eval.py`, `scripts/label_page.py` | No |
| 2 | New checker, beside the old one. **Built, pull request #51. Test A: no model passes** | new `src/vp/visuals/`; prices move to `ledger/estimate.py` when it is our turn | **Test A** |
| 3 | World and picture ideas. **Built, pull request #84** (on unless `VP_PICTURE_DIRECTION=off`) | new `visuals/direct.py`; `providers/pixabay.py`, `openverse.py` | No |
| 4 | Search in several libraries and client clips; key only when needed; save the known person or place. **Coverr is built and switched off, pull request #53** | new `visuals/sources.py`, `providers/coverr.py`; `providers/pixabay.py`, `pexels.py`, `openverse.py`; `config/providers.yaml`; licence list in `render_adapters.py` | No |
| 5 | Real photos with gentle movement as a fallback. (AI-made still pictures: from test video 3 on) | new `visuals/sources.py`; `providers/openverse.py` | No |
| 6 | Connect: new order, best seconds, final check and repair, with the two questions about text and faces | `pipeline.py`, `edit_adapters.py`, `render_adapters.py` | **Tests B, C** |
| 7 | Remove the old route once the new one has passed | `visual_story.py`, `stock_probe.py`, `plan_grounding.py`, `providers/pixabay.py` | No |

- One pull request per step. Step 3 and everything after it that uses the checker waits for the result of Test A. Step 6 needs Editing's cut plan. `pipeline.py` is changed by one lead at a time. In `visual_story.py` Editing changes only the timing; I remove the old picture part in step 7.
- **Deadline:** `gpt-4o`, which plans and judges pictures today, is switched off on **14 January 2027**. Script needs the same change, so the coordinator should name one person for it.
- No test disappears quietly. Before step 7 the coordinator gets a list of old tests and what replaces each one.

## Cost
Estimates from today's list prices, for one finished minute with about 17 shots:

| | |
|---|---|
| Picture ideas and first sorting | $0.07 |
| Strict check and final check | $0.03 with a cheap model, $0.26 with a stronger one |
| **Expected** | **$0.10 to $0.33** |

- Test A looked for the cheapest model that passes. None passed (28 December).
- **Covered text and faces:** at most about 1 cent more per minute (my estimate: about 6 extra pictures and two short answers per shot, with the stronger model). It fits in the range above.
- **Known person or place:** no extra cost. The words come with the search result or from the client.
- Today: 19 cents for the 42-second herbs video, about $0.27 a minute.
- With Script ($0.31 for a one-minute video) and Voice ($0.09), we reach about $0.50 to $0.73 of the $1.00 target. Platform owns the total.
- Coverr: free for testing, then about $18 to $24 a month.
- **Small calls look dearer than they are.** Outside a job, the shared spend record counts each call at its highest price and at least 1 cent. So the test sends eight items in one call.

**Paid tests.** None before the owner has started the spend record and the coordinator has given the day.

| Test | What | At most | Status |
|---|---|---|---|
| A | Four models through OpenRouter: GPT-6 Luna, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, GPT-6.1 Terra. One small trial call each comes first. Models that pass round 1, and always Luna and Haiku, run a second time in other groups (worst case $2.30 with the trials). The rule for choosing is fixed in `tests/visual_eval/RULE.md` | $2.50 | **Done on 28 December: no model passes, nor does the pair.** Real cost $0.47, booked $1.10. See `roles/visuals/reports/2026-12-28_test-a-result.md` |
| B | Ten unseen topics, pictures only | – | Not approved |
| C | Two finished videos | – | Not approved |

## Risks, and what I am unsure about
- **The checker may still be fooled,** above all by near misses and abstract sentences. That is why test A comes first and a person judges test B.
- **Library rules.** Coverr clearly allows SaaS. It forbids using its clips to test AI models, so they never go into our test set. Whether our checker may look at a Coverr clip is not said in plain words; I read it as allowed, because we judge the clip and not the model. The Pixabay and Pexels terms are not clear for an automated product, and Pexels gives out no new keys now. We need written answers before launch; Storyblocks is the paid way out.
- **AI-made clips inside free libraries.** Coverr marks them, and we leave them out; I found no mark in Pixabay's documentation. The checker looks for signs of it. It will not catch all.
- **AI prices and models change quickly.** The checker works with two suppliers.
- **Time.** The picture step took 5 to 8 minutes in December. Searching in parallel should help; not measured.
- **Unsure:** how well cheap models judge (Test A answers this), and how often nothing fits on hard topics (only Test B can answer this).

## What I need from the owner
**Make the free Coverr key** at coverr.co/developers. It goes into the key file, not into a chat or report. There is no hurry: Coverr is switched off until Editing has finished in `render_adapters.py`.
