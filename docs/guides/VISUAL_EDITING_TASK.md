Owner's specification for precise footage, no repeated clips and news-editing grammar. Commit `2c9c054` started this work; it has not yet been proven by a real run.

# Task: precise footage, no repeats, and edited like a story

- **Repository:** `C:\Users\L14\Documents\content-engine-full-pipeline\video_pipeline`. Read `AGENTS.md` and `docs/HANDOFF.md` first.
- **Reference:** `job_8414348dd4c7` is about the Strait of Hormuz and petrol prices. Its timeline had **23 shots from only 11 unique Pixabay clips**, and several shots were generic: a random sea, a random ship.

**Goal:** every shot is precise for its sentence, no clip appears twice, and the sequence follows basic news-editing grammar.

Keep changes practical:
- one focused test per item;
- one full suite run at the end;
- then one real run, with the owner approving at both gates.

**Never weaken:** spending caps, approvals, network policy, key redaction or QC.

## 1. Visual brief for each sentence (shot planner)

For each narration sentence or phrase, the planner returns a **shot intent**:

- **subject:** a visible object, for example "oil tanker";
- **context:** where or what situation, for example "narrow strait, sea lane";
- **shot size:** `wide` (establishing), `medium` or `close`;
- **2–3 search queries** combining subject and context, for example "oil tanker strait aerial";
- **exclude terms:** what it must not be confused with, for example yacht, sailboat, cruise, beach or waterfall for an oil-tanker shot.

Put a short visual style guide in `config/style_guides/visual_news.md` and load it into the planner prompt, the same way the script style guide is loaded. Make its content part of the cache key. The owner must be able to edit it.

## 2. More precise selection

1. **Hard filters.** The clip's tags must contain the subject, and must not contain any exclude term.
2. **Stricter picture check.**
   - The model scores the preview image on whether it shows "the subject **in this context**" and, separately, whether it is obviously something else, such as a yacht instead of a tanker.
   - Minimum score 8/10 for the subject, and fail on "obviously something else".
   - Also return the **shot size** the image actually shows (wide, medium or close).
3. **Pixabay photos as a second source.** Pixabay's image API (same key and hosts; check this against the documentation before relying on it) has far more photos of specific subjects, such as maps, petrol pumps and price boards. Use a photo with a slow pan when no good video exists for a shot.
4. **Generated information cards, made locally, for facts footage can't show:**
   - a **map card**, for example the Strait of Hormuz location, from a map image the owner supplies;
   - a **number card**, for example "Brent $117", rendered locally with the existing ASS overlay on a plain background. The figures come from the sourced script.

   These cost nothing and render cheaply.

## 3. No repeated footage (hard rule)

- **Each Pixabay video or photo ID appears at most once per video.** This is enforced in the timeline compiler and checked by edit QC. A repeat fails QC.
- If there isn't enough unique footage:
  1. search more (the next page, or the scene's alternative queries);
  2. then use a Pixabay photo;
  3. then an information card;
  4. then hold the previous shot longer, within the maximum shot length.

  Never reuse a clip.
- Remove the `allow_reuse` path from normal briefs. Keep it only as an explicit, owner-set override that the approval-2 output flags clearly.

## 4. Edit grammar (the edit planner)

FFmpeg only renders what the edit plan specifies, so these rules go in the planner:

1. **Each beat is a short sequence of different pictures**, in any order of size, matched to the script's fact → meaning → consequence. For example: tanker in the strait, price board, petrol pump nozzle. *(The owner dropped the fixed wide → medium → close order on 27 Dec 2026, because it made every video feel the same.)*
2. **Shot length follows the content,** inside the style limits: a quick opening, then quick and calm stretches. The finished file is measured for this; see "Rhythm" in `docs/EDITING.md`.
3. **No two consecutive shots of the same subject at the same shot size,** which looks like a jump cut.
4. **Cuts land on pauses or stressed words** from the narration timings. A number card appears exactly when its number is spoken.
5. **Section changes** (from the outline) get the existing short crossfade. Everything else is a hard cut.

## 5. Approval 2 shows the visual story

For each shot, approval 2 lists:

- the sentence;
- the subject, context and shot size requested;
- the chosen clip, photo or card, with its ID, picture score, actual shot size and Pixabay page;
- confirmation that no ID repeats.

## Done when

The full suite passes from a fresh clone, and one real run on the Hormuz and petrol-price topic produces a video with:

- **no repeated clip IDs;**
- every shot's subject matching its sentence;
- every rhythm measurement of the finished file passing;

and the owner approves it at both gates.

Report the per-shot table, the number of unique sources, and the render time.

## Subject fallback when stock has no match

Cards appeared when a planned subject had no matching stock, such as an abstract action the
library does not tag. The stock step now tries a short ladder before a card:

1. **Planned subject**, then the shot's `alternates` (at least three substitute subjects, best
   first). Each candidate gets a free tag probe against real clips; a candidate with no tag
   match is skipped.
2. **One text call** that chooses a replacement subject using only tags that real clips carry,
   and marks the shot as replaced so Approval 2 shows the old and new subject.
3. **Openverse**, a second free library, before giving up on footage.
4. **A generated card** only when no step above finds usable footage.

The script also writes 4-6 `visuals` per narration line as camera search hints, best first.
They are search hints only and are never spoken. Stock searches Pixabay and, when
`PEXELS_API_KEY` is set, Pexels, whose clip ids are `pexels:<id>`; the key is optional and an
unset key keeps the previous behaviour.
