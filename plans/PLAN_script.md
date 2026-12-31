# Plan: script

Script lead. First version 26 December 2026, brought in line with the owner's decisions on 27 December. Research: `RESEARCH_script.md`. Sample scripts: `roles\script\reports\2026-12-26_sample-scripts.md`.

## Decided by the owner (27 December)
- The script stage is replaced as proposed here, not patched (decision 1).
- The hole in the fact check is closed first, before the new stage (decision 6).
- Test money: **$1.00 in total**, false-sentence test first (decision 14). The $4.00 test is replaced by a smaller one; the $6.00 test with 12 briefs is not approved.
- `gpt-4o` stays until it stops working. No work on replacing it now.

## Recommendation
**Replace the script stage with a small new one, instead of patching the old one again.** The idea in one line: *collect good facts first, write freely from them, check every sentence against the source text, repair only the sentences that fail, and never throw a script away because of its length.*

**Know this until the rest is done:**
1. **The repaired fact check is on `main` since 28 December** (#57). How well the model behind it judges is not measured yet, so keep comparing every script with its sources by hand until the planted-error test has run.
2. **`gpt-4o` is switched off on 14 January 2027.** The owner replaces it when it stops.
3. **The Urdu speaking rate is about 16 characters a second, not 12.** Voice corrects the setting.

## How it works

| Step | What happens |
|---|---|
| 1. Understand | From the client's one or two sentences: who watches, what they want, one clear promise, tone, language, length. Anything the system assumed is shown on the start screen. It does not stop to ask. |
| 2. Research | 3 to 8 questions from different viewpoints (viewer, expert, sceptic), fewer for a short video. We read the pages and save 12 to 32 **fact cards**: the fact, the exact quote, source, date. Code confirms that each quote really is on the page. |
| 3. Angle and hook | Three different openings, each with title promise, spoken line, first picture and optional bold screen text. The best one wins. The story shape follows the topic (question, myth, how-to, story, problem and solution) and varies per channel. |
| 4. Write | One strong model writes the whole script as speech, straight in Urdu or English, never translated. Each sentence notes which cards it uses. |
| 5. Check | **A model from a different company** sees each sentence, its neighbours and the quotes. It decides what is a fact, advice, opinion or question; the writer has no say in that. Code checks every number written in digits, in Urdu and English. Names and numbers in words are left to the model. |
| 6. Repair | Only failed sentences are changed: say exactly what the source says, or remove them. Then **the whole script** is checked again. At most two rounds; what still fails is deleted, and the result is checked once more. |
| 7. Read aloud | A last edit for rhythm and natural speech. Changed sentences go through step 5 again. |

**Length** becomes a target. The writer gets the measured speed of the chosen voice. If the script is long, whole sentences go, least important first. If there are too few facts, the video gets shorter ("good material for 60 seconds, not 3 minutes") instead of failing or being padded. Fewer than two independent sources still stops a news or explainer job, and the client gets a helpful message with a suggested topic.

**Marketing** uses two kinds of cards. *Client cards* come only from what the client typed, uploaded or confirmed from their own website. *World cards* come from research about the problem or market. A sentence about the client's product needs a client card, so research can never invent a product claim.

**Client brings a finished text:** they choose "use my words exactly" or "improve it". Both are checked. Unsupported sentences are shown with a suggestion and are never changed silently.

**Presenter on camera:** first person, short breaths, natural break points. The script marks which lines the presenter speaks on screen: at least 4 seconds at a time, and about 5 to 15 seconds when the presenter comes from a photo.

**Same rules for every topic.** One core guide, one short sheet each for news, explainer and marketing, and one language sheet for Urdu and English. No topic word lists.

## What I took from others, and what I rejected
Taken: viewpoint questions (STORM), one-fact-at-a-time checking (SAFE, VeriScore, MiniCheck), the three-part hook (marketingskills), story shapes and a critic that names the exact fault (OpenReels), signs of AI writing (humanizer), page reading (Trafilatura).

| Rejected | Why |
|---|---|
| More patches on the current stage | Every new topic finds a new exception, and the check underneath is hollow |
| One strong model doing everything in one call | Cheapest and often good, but nobody can see where a fact came from. I keep it as the **opponent in the blind test**: if our steps do not beat it on quality, we simplify |
| Taking over STORM or GPT Researcher whole | They write articles, and bring a second system to maintain |
| A team of many AI agents | More cost and more failure points, with no proof that it is better |
| Training our own Urdu model | We have no scored scripts to train on |

## How we will know it works

**Now, within $1.00:** 120 planted sentences, half false, half Urdu, about invented pages. Pass: **every** wrong number and name is caught, at least 95% of all false sentences, and at most 10% of the true ones are refused. It runs once on `gpt-4o` (estimate $0.16 to $0.30, stops itself at $0.70). If money is left, it runs a second time, on a model from another company or to see whether the result is stable.

**What this smaller test cannot prove:** which model writes best, how good the Urdu sounds, that whole videos finish, and that long real pages work as well as these short ones.

**Later, not approved and without a budget:**

| Test | Pass |
|---|---|
| 12 hidden briefs from the coordinator finish without help | At least 11 of 12. The rest stop with a clear, correct reason |
| A person checks every sentence of the 12 scripts against the sources | No unsupported claim |
| Spoken length, once Voice has recorded it | Within 15% of the length the script promised (the existing check, unchanged) |
| Blind comparison with today's scripts and with the one-call opponent | The new one is preferred at least 7 times out of 10 |
| Owner's score; Urdu also by a native reader | 8/10 or more |

Until then, the one full video at the end (decision 14) is the only real look at the new scripts.

**Replacing the person at script approval** stays off until the owner decides. My proposal: ask for it after 30 scripts in a row in which a person found no factual error. Health, money, law, religion, politics and named living people should keep the person longer.

## Working with the others

| Lead | They get from Script | Script needs from them |
|---|---|---|
| Voice | Text in segments with fixed ids, tone per segment, stressed words, English words marked, digits left as digits (Voice turns them into words) | **Characters per second of the chosen voice, before writing starts** |
| Visuals | Per sentence: what the viewer must understand, real people or places named, mood | They write the search words themselves; the script stops doing that, because "every line must be filmable" makes the writing stiff |
| Presenter | Which lines the presenter speaks on screen; a sentence end at least every 40 seconds (Voice's limit) | Video or photo, and what this presenter can do |
| Editing | Bold opening words (at most about 6), key words, chapters, best moments | Maximum text length on screen in Urdu, 16:9 and 9:16 |

This table fits the first versions of the Voice and Presenter plans. I have not yet compared it with the Visuals and Editing plans. With Voice, still open: whether English words in Urdu are written in Urdu or Latin letters; Voice's test decides.

Sentence numbers stay fixed after approval, so all areas can point to the same line. Existing fields of the script file stay, and new ones are added, so nothing downstream breaks.

## Steps

| # | Step | State | Files |
|---|---|---|---|
| 1 | Close the hole in the fact check | [#57](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/57), merged 28 December | `src/vp/source_gate.py`, the evidence review in `src/vp/providers/ollama.py` |
| 2 | Planted errors and the runner | [#58](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/58); the paid run waits for its day | `tests/script_eval/` |
| 3 | New stage beside the old one, switched off | [#59](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/59), tested on saved pages with hand-written replies | `src/vp/scripting/` |
| 4 | Script format: one shape per sentence with fixed id, sources, tone, stress, on-camera; room for the quote mark (below) | [#66](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/66), and the new stage writes it in [#69](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/69) | `ScriptSegment` in `src/vp/contracts/capabilities.py` |
| 5 | Connect it behind a switch | [#73](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/73), switched off; waits for the coordinator's check and the owner's yes | `src/vp/pipeline.py`, `src/vp/scripting/adapters.py` |
| 6 | Remove the old script code and word lists | after 5 has proved itself | `src/vp/providers/ollama.py` |

Voice corrects the Urdu speed; Script uses the new value.

**Later, only if the owner decides to build the AI director: a quote mark per sentence.** The director may show short quotes on screen, and an exact quote can still be false ("no proof that X attacked Y"). So each sentence gets one or more marks: *plain, denial, doubt, source, limit*. Details: `PLAN_ai-director.md`, section 4.
- My expectation: the checker can give the mark in the same call, because it already reads every sentence. That adds an estimated 0.1 to 0.4 cents per check at `gpt-4o` prices. Not built, not measured.
- A missing or unknown mark counts as "do not quote".
- The mark belongs to the exact text that was checked. A changed sentence needs a new mark; if the read-aloud edit is undone, the earlier marks come back with the earlier text.
- The planted-error set would need its own sentences for this. Today it does not measure marks.

About 130 existing tests describe the old stage. None is deleted quietly: before step 6 the coordinator gets a list that shows, for each one, the new test that is at least as strict.

## Cost
**Measured, old stage** (five 90-second news runs that stopped at the script, `docs/PROGRESS.md`, 12 December, `gpt-4o`): $0.19 to $0.22 for all text steps, of which the fact check $0.04 to $0.06. Two runs with one search-and-rewrite round had cost $0.33 and $0.36 at Approval 1.

**Highest cost of the repaired check in the old stage** (calculated): about $1.30 for a 60 to 90 second news script if every retry is needed and all pages are full. The approved amount stops it first. This is one more reason to connect the new stage, where the checker reads short quotes instead of 16 pages. Details: `roles\script\reports\2026-12-27_fact-check-and-new-stage.md`.

**Calculated, new stage** (one repair round; prices of gpt-6-luna for reading, gpt-6.2-sol for writing and Gemini 3.8 Flash for checking; hidden reasoning tokens not counted, so it could be double):

| | English | Urdu |
|---|---|---|
| 1 minute, small research | $0.09 | $0.10 |
| 1 minute, full research | $0.15 | $0.16 |
| 3 minutes, full research | $0.22 | $0.25 |
| 1 minute, small research, everything at `gpt-4o` prices | $0.22 | $0.23 |

**Calculated for the models that would run today** (`gpt-4o` writes, `gpt-4o-mini` reads, Gemini Flash-Lite checks; with search and the old editorial review): $0.11 to $0.13 for one minute, $0.15 to $0.18 for 90 seconds, $0.23 to $0.28 for three minutes.

**How a one-minute video fits its share.** Platform gives Script $0.20 per video plus $0.12 a minute, so $0.32 for one minute.
1. Research grows with the length: 3 questions and 4 pages of 5,000 characters up to 75 seconds; 5 and 6 up to 150; 8 and 8 above that. This saves about $0.06 per short video.
2. The checker reads the short quotes, not the whole pages again. Today the pages are most of what the check costs.
3. A cheap model reads the pages. This is allowed because code confirms every quote.
4. Only failed sentences are repaired.

## Paid tests
At most $1.00 in total, and not before the coordinator confirms the spend record and gives the test its day.

## Risks
- **Urdu quality is my biggest doubt.** No public test shows which model writes good spoken Urdu, and I found no good Urdu script prompts. Only a native reader can judge it.
- **The checker can be wrong too.** That is why it comes from another company, and why the planted-error test comes first.
- **A true quote from a bad source still passes.** Two independent sources for surprising claims, and dates for news, reduce this but do not remove it.
- **YouTube does not pay for "mass-produced, generic, repetitive" videos.** This concerns the whole product, not only scripts.
- **My own bias:** I am a Claude model, so I should not choose the writer. The blind test does.

## Still open
1. **Who is the native Urdu reader?** Needed for the 60 Urdu test sentences and for the first Urdu script.
2. **Which second company checks the scripts?** The owner has only an OpenRouter key. Proposal, not decided: `roles\script\reports\2026-12-28_openrouter-proposal.md`. The connected stage uses Gemini Flash-Lite, because it already has a price in the code. The new stage refuses to run with one company for both. The planted-error test can show whether Gemini, already in the code, is good enough.
3. **Which model writes?** The blind comparison has no budget now. Three candidates: `gpt-6-luna` (by far the cheapest), `gpt-6.1-terra`, `gpt-6.2-sol`. Until then `gpt-4o` stays; it stops on 14 January 2027.
4. **A shorter video when there is too little material** is part of the replacement as I proposed it. The owner has not confirmed it separately.
