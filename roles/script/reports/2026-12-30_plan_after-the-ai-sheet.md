# Plan after the owner's answers to the AI sheet

Script lead, 30 December 2026. A plan: nothing is built, nothing paid. It needs the coordinator's yes. Visuals agreed to the form of part 2 on 30 December, with five changes that are in here.
Answers: `sheet_ai-urdu\answers.txt`. I read them with the key myself; the coordinator's count is right.

## What the answers say
- The Urdu is found (6 of 6). The choice of pictures is not: "cases first" is not built as it is.
- **The people were partly my mistake, not only the library's.** I searched by activity ("farmer phone": 0 clips). By country and place the library has an Indian farmer in his field (139178, 139232, 243239), an Indian man with a phone (47023) and a village schoolgirl (243610). Counted free on 30 December with 38 Pixabay searches, previews looked at. Limits: "pakistan village" is mostly landscape, "poor family" and "indian student" have none, and people and topic in one clip hardly exist.
- **Today's film was "clearly" about AI with only 4 of 18 shots showing it: three drawn pictures and one artificial robot face over text.** My way had 4 as well, 3 filmed and 1 drawn, and got "a little". So drawn signs tell it more plainly than real screens and robots. One person, one film: a hint, not a proof.

## Part 1: the program writes this Urdu every time (new way of writing, switched off)
1. **Show it, do not describe it.** The writer gets the approved text as a model: bare notes on one side, the spoken text on the other, without the two sentences the owner criticised. Later also the approved pairs from the second sheet.
2. **Two new instructions from the owner's remarks:** no rare abstract nouns ("نابرابریوں"); say what somebody does instead of translating an expression ("عورتوں کو نیچے کرنے لگا").
3. **A second look by ear.** A model of another maker names, for each sentence, words that nobody would say. Only those are rewritten, once, and the facts are checked again afterwards. This judge counts only if it passes an exam first: the owner's own answers (6 parts, 2 criticised phrases, then 10 pairs). If it fails, it is left out.
4. **Guard against copying.** The model text is about AI. If the video's facts are close to it, another example is used, and code refuses a script that repeats a stretch of the example.
5. The counts (`spoken_counts`) stay information. Model text: 12.8 words per sentence, no bookish word; today's: 19.4 words, 2 bookish. They cannot see the owner's two faults, so they are no pass mark.

## Part 2: the script says who is meant (form agreed with Visuals)
**The note.** One optional field `picture` in `ScriptSentence` (`contracts/capabilities.py`), a small class of its own, only in the new way of writing. It is made after the last fact check from the final words and their fact card, and saved before approval 1. Unknown stays empty.

| Field | Content |
|---|---|
| `who` | "elderly farmer": job and age stand here |
| `people` | man, woman, both, child or "" |
| `country`, `life` | only when the sentence or its fact card says so; "" is the normal case |
| `place` | "village field" |
| `does` | "sends a photo of a sick plant" |
| `topic_here` | how the topic is seen here, as seen and not as meant: "an answer on a phone screen" |
| `things` | up to two things that can be shown without any person: "sick mango leaf", "phone" |
| `numbers` | label, value, of; only from the fact card, checked by code. 93 and 68 of 100 is a drawing, not a clip |

**The way to the pictures.** `complete_visual_beats` in `visual_story.py` joins several sentences into one scene, so a scene gets a list of notes in the order of the sentences; the list stays empty when the sentences do not add up. Editing changed that file last: **the coordinator says who takes the turn.** From the scene on it belongs to Visuals.

**What Visuals does with it.** Search by country and place first. A separate answer, "the people fit: yes, no, nobody to be seen"; "no" counts as against the words. No pass mark changes. If nobody fits: a thing or a place without people, then a drawing, never the nearest person. Each sentence of a scene gets a shot first; person, topic in use, result is a wish.

**Not proven:** that the picture model sees "poor" or "man" reliably. Visuals wants to measure it on the clips of the AI sheet, a small paid question that needs the owner's yes.

## Part 3: the topic stays visible
- Script: every part of the script has a case in which the topic itself can be seen in use. The research questions ask for real cases with a named place.
- **"Most shots" (10 of 18) cannot be reached for the script of video 1 with this library** (Visuals, from the real answers of the paid trial): chosen today 4; at most 5 as the rules stand; at most 6 with product names allowed; more drawn library clips change nothing. The numbers cover only clips that were searched and judged for those 18 shots. A script with cases in use may reach more; nobody has measured that.
- So the topic has to be drawn over the real film by our own program: an answer on the phone, a frame around the sick leaf, two bars for 93 and 68. Visuals proposes the same and offers three samples (`roles\visuals\reports\2026-12-30_proposal-pictures-that-fit.md`). My part is `topic_here` and `numbers`: they say what is to be drawn.

## Order
1. Part 1, points 1, 2 and 4, in one small pull request with free tests. Can start at once.
2. The note of part 2 in a second small pull request; then Visuals reads it.
3. The three drawn samples are Visuals' offer; nothing for me to do there.
4. Part 1, point 3, and the research questions of part 3, after the second sheet is answered.
5. The paid comparison (at most $1.00, rules in `tests/script_eval/README.md`), only after "run the test".

## The largest risk
My text stands on five real cases that I looked for by hand. The program found one real page for the same topic. The writer can only tell cases that the research brings, so good instructions alone may not be enough. Only the paid run shows it.
