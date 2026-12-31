# Plan: the AI director

Editing lead, 27 December 2026. Step 5 of `PLAN_editing.md`, written out in full.

**State: version 2, checked by the coordinator (`reviews/2026-12-27_PLAN_CHECK_ai-director.md`); the four corrections are in. Nothing is built and nothing was spent.** I start when pull requests 52, 54, 60, 62 and 63 are merged **and** the owner says "build it".

## 1. What it is

**The AI director is one AI call that reads the finished script with its spoken timing and decides how each part should be shown.** It chooses from a fixed menu. Our own code then builds the edit, checks it and renders it.

Think of a film director and a camera crew: the director says "show these two places as a list, now, while the voice names them". The crew knows how.

**It never** writes FFmpeg commands or timelines, sets exact seconds, picks or replaces footage, writes new words, or judges facts.

## 2. Why we need it

Today the code picks the treatment **without understanding the text**. `recipes.py` makes a repeatable but blind choice: it does not know that a sentence names two places, gives a price or asks a question.

In the before/after test the owner praised exactly the things that need understanding:

| The owner liked | Who did it in the test | Who does it in a real video today |
|---|---|---|
| Place names on screen while they are spoken | I, by hand | nobody |
| The question "Ab aage kya hoga?" | I, by hand | nobody |
| Large opening text | I, by hand | nobody |
| Split picture, changing pace | code, blindly | code, blindly |

Result of that test: new 7.5, 8 and 8, old 6, 6 and 6 (`roles/editing/reports/2026-12-27_blind-test-result.md`). **Without a director or a person, real videos will not reach that look.**

## 3. What it decides

For each spoken phrase, one line of answers:

| Decision | Choices | Ready? |
|---|---|---|
| Treatment | full picture; jump closer; two, three, four or five windows | built, PR 54 |
| Pace | quick, normal, calm | built in `recipes.py`, but chosen blindly |
| Stressed word | the word on which the picture changes | built, but chosen blindly |
| Text on screen | none; counting number; list; chapter label | built, PR 60 |
| Text on screen, new | **name label** for one person or place, only when the picture is known to show them (section 4); **key words** | to build |
| Opening | one of four designs, or no text opening | built, PR 60 |
| Reason | one short sentence, for the report | to build |

Later, when the other parts exist: strongest picture first (Visuals), presenter framing (Presenter), music mood (step 6).

**The style and the client stay in charge.** The style sets the shortest and longest shot, the zoom limit and the caption look. A client clip at a fixed second and the presenter's times are given; the director works around them.

### Example, from pair 2 of the test
The voice says: "... attacks, including the Shaibah oil field and King Fahd International Airport ..."

| Field | Answer |
|---|---|
| Treatment | full picture |
| Pace | normal |
| Text | list, two items: "شائبہ آئل فیلڈ" and "کنگ فہد انٹرنیشنل ایئرپورٹ" |
| Reason | two places are named one after the other |

The code finds the second at which each name is spoken and shows it there.

## 4. The words on screen

This is the most important safety rule, because a wrong word on screen is as bad as a wrong word in the voice.

1. **The director may only quote.** Names, numbers, list items and key words must stand in the spoken script, word for word and next to each other. Code compares them; anything else is thrown out.
2. **A quote may not say more than its sentence.** An exact quote can still be false: "no proof that X attacked Y" contains "X attacked Y", and "up to 50%" contains "50%". See below.
3. **A single name is a claim about the picture.** A name over stock footage says "this is that person". So a name label is allowed only when the picture is known to show them: the presenter, a client clip the client has named, or a photo whose source names the person. **I apply the same to places.** If it is not known, no label. Names in a list are fine, because a list belongs to the voice and not to the picture. A single name may not slip through as "key words" either.
4. **New wording comes from Script**, after the fact check: the opening line, a list heading, a question such as "Ab aage kya hoga?".
5. **Limits as built:** at most 6 words in English and 5 in Urdu, two lines in 16:9, three in 9:16, one text at a time.

**What this saves:** Script does not have to write the numbers and lists. It writes only opening lines, headings and questions, and gives one mark per sentence (net 4 below).

### How code stops a quote that changes the meaning
**When in doubt, no text is shown.** A missing text costs little; a false one costs trust.

| Net | What it does |
|---|---|
| 1. The whole sentence is read, not only the words next to the quote | If the sentence has a word from one of the groups below and the quote leaves it out, the quote is refused |
| 2. The sentence after it | If it takes the statement back ("this is wrong", "یہ غلط ہے"), the quote is refused |
| 3. Numbers | The quote must hold the number with its unit **and** its limit: "up to 50%", never "50%" |
| 4. A mark from Script's fact check | It marks each sentence as plain, or names what it holds: denial, doubt, source or limit. Denial, doubt or source: no quote. Limit: only together with the limit. This net catches what word lists miss |
| 5. A person, at approval 2 | Each text is shown next to its full sentence |

| Group | English, for example | Urdu, for example |
|---|---|---|
| Not | not, no, never, without, false | نہیں، نہ، بغیر، غلط، تردید |
| Doubt or condition | may, could, if, alleged | شاید، ممکنہ، مبینہ، اگر، سکتا |
| Source | says, claims, according to | کے مطابق، دعویٰ، ذرائع |
| Limit | up to, about, more than, at least | تک، تقریباً، سے زائد، کم از کم، تجاوز |

**I tried a first word list on three real scripts of ours, 31 sentences** (the words only, no program built):
- It blocks 10 of 31 sentences, some of them needlessly. That is acceptable.
- The list with Shaibah and King Fahd Airport, which the owner liked, stays allowed.
- **It missed one:** "the price even exceeded 117 dollars" (تجاوز was not on the list). So word lists alone are not safe, and net 4 is needed. **Until Script delivers that mark, no numbers and no statements are shown, only lists of names** from sentences that pass nets 1 and 2.

## 5. How it works, step by step

| # | Step | Who |
|---|---|---|
| 1 | Cut the script into numbered phrases, with the length of each and the real pauses | code |
| 2 | Add for each phrase what the chosen clip shows, its shot size and length; add the style, 16:9 or 9:16, and the choices of the client's last videos | code |
| 3 | **Choose from the menu for every phrase** | **AI, one call** |
| 4 | Check every choice against the rules in section 6 | code |
| 5 | Work out exact seconds, cuts and layouts | code (`recipes.py`) |
| 6 | **Check this plan against the pace rules, before anything is rendered** | code, with the same calculation as the check on the finished file |
| 7 | Build, render, run all quality checks on the finished file | code, as today |

**Place in the pipeline.** Today: shots, stock, voice, lips, captions, **director**, edit plan, timeline. The leads have agreed on a better order: voice, cut plan, then footage and lips. The director works in both. In the new order it gets picture ideas instead of finished clips.

**Repeatable.** The answer is saved with the run. Rendering again uses the saved answer: no new call, no new cost, the same edit. A changed script or voice makes a new call.

**No extra human step.** At approval 2 the person sees, next to the preview, the choices and reasons, each text with its full sentence, and the mark if the automatic recipes were used.

## 6. Rules the code enforces

- Only choices from the menu, only existing phrase numbers.
- Text on screen: the rules in section 4.
- **The pace must fit before rendering.** The director may ask for "calm" everywhere, but the video still has to pass the pace check. So code measures the plan first. If it does not pass, the director's pace choices are taken back one at a time, the latest first, until it does. If that is not enough, the automatic recipes take over. A video is never rendered from a plan that is known to fail.
- Not too much: at most one window group per 20 s and never two jumps in a row (both as today); at most one text per 8 s (new, to be tuned).
- Captions, text and faces must not cover each other. **New:** captions also stay off the numbers of a chart. In pair 3 they covered them.
- "No clip twice" and every quality check stay exactly as they are.
- Script text partly comes from web pages. It is handed over as material, never as instructions. A trick sentence could at worst cause a poor choice from the menu.

### When something goes wrong

| What | Then |
|---|---|
| One choice breaks a rule | only that choice is replaced by the simpler one, and the report says so |
| The plan does not pass the pace rules | pace choices are taken back, as above |
| The whole answer is unusable | one more try; after that the **marked fallback** |
| It is unclear whether a call was paid | it is never sent again, it stays counted as spent, and **the video continues with the marked fallback** |
| Spending limit or kill switch | the run stops, as everywhere |
| A quality check fails | the run stops, as today |

**The marked fallback** is an edit made by the automatic recipes of today. The coordinator allows it under `ACCEPTANCE.md` B5, on these conditions:
- the reason is saved with the run;
- approval 2 shows it clearly;
- the automatic edit passes exactly the same checks; if its plan does not pass either, the run stops before rendering;
- in the paid test, a fallback counts as a failure of the director.

## 7. The critic: build it later, not now

`PLAN_editing.md` puts a critic in the same step: an AI that looks at the preview once and asks for one repair. **It is left out of the first version; the coordinator agrees.**

- The measurements on the finished file already catch rhythm, freezes, sound and a voice that ends early.
- Visuals is building a final check that looks at every shot anyway. The coordinator will bring two questions there: "Is text covered or unreadable?" and "Is a face covered?" One look is cheaper than two. **Until then only the person at approval 2 sees such faults.**
- I am not sure how well an AI judges beauty.

If the test in section 10 shows faults that nobody catches, we add it then.

## 8. Model and cost

- **Model:** `gpt-4o`, as the owner decided for the test phase. It is one setting, so it can be changed later. It writes no text, so its Urdu style does not matter; it must only understand Urdu.
- **Suppliers:** nothing new. No new host, no new key.

| | Estimate with the prices in our code ($2.50 and $10.00 per million tokens) |
|---|---|
| One-minute video: about 4,000 tokens in, 1,000 out | **about 2 cents** |
| Three-minute video: about 8,000 in, 2,500 out | **about 4.5 cents** |
| If a second try is needed | double |
| Editing's share in the cost plan | 5 cents per finished minute |

These token numbers are estimates, not measurements. Every call goes through the normal spend record and its limits.

## 9. What I need, and from whom

| From | What | When |
|---|---|---|
| Owner, coordinator | Merge of 52, 54, 60, 62 and 63 | before step A |
| Coordinator | My turns: `pipeline.py` after my small lines there and Script's new stage; `contracts/capabilities.py` after Voice and Script; `config/profiles/*.yaml` after Voice and Visuals | for step D |
| Me, after pull request 55 | The small lines in `pipeline.py` listed in `roles/editing/HANDOVER.md`, among them the caption styles | before real videos look like the test |
| Script | Opening line, list heading and question, fact-checked, with fixed sentence ids | for step D; until then no opening text |
| **Script, new** | **One mark per sentence** from the fact check: plain, denial, doubt, source or limit | for step D; until then no numbers and no statements on screen |
| Voice | The list of real pauses | useful, not required |
| Visuals | What the clip shows; where the main subject is; **whether the picture is known to show a named person or place** | the first exists; the others later. Until then no name labels over found footage |
| Presenter | Face position | later |

## 10. Steps

| # | Step | Files | Paid? |
|---|---|---|---|
| A | Menu, check of every choice, quoting rules, pace check of the plan, connection to `recipes.py`. Tested with stand-in answers, good and bad ones | new `src/vp/edit/director.py`; `recipes.py` | No |
| B | Name label and key words; **new design for the list box** (owner's wish); captions off chart numbers | `media/graphics.py`, `captions.py` | No |
| C | Instructions for the AI, the call itself, spend record, saved answer. Tested against a fake service | `edit/director.py`, one adapter | No |
| D | Connect it, **switched off by default** | `pipeline.py`, contracts, profile | No |
| E | Paid test | - | up to **$1.00** |

One small pull request per step. A to C build on files that exist only in the held pull requests. So they start after those are merged, and only on the owner's word. If the owner wants to see the new box first, B can go before A.

### How we will know that it works

**Free, before any paid call:**
- **a quote that drops a "not", a doubt, a source or a limit is refused, in Urdu and English**; at least 40 sentences, half of each language, with the sentences "no proof that X attacked Y", "up to 50%" and "exceeded 117 dollars" among them, and also harmless ones that must stay allowed;
- a name label over footage that is not known to show that person or place is refused, also when it comes as key words;
- "calm" for every phrase still gives a plan that passes the pace rules, in every style we ship; a plan that cannot pass is never rendered;
- a call that may have been paid is not sent again, and the video goes on with the marked fallback;
- a choice outside the menu, an invented word, a changed number, too long a text and a wrong phrase number are all refused;
- an empty, broken or cut-off answer ends in the marked fallback, never in a broken video;
- rendering again makes no second call;
- with the switch off, every video is exactly the same as before.

**Paid test, up to $1.00:**
1. The director works through **10 scripts it was not tuned on**, Urdu and English, 16:9 and 9:16, with no code change in between. Pass: all 10 give a usable plan **without the fallback**, at most 1 in 10 single choices is refused, and no shown text says more than its sentence. I read every one next to its sentence; the coordinator checks.
2. A new blind test for the owner: 4 pairs with archive voices and clips, today's automatic recipes against the director. Both sides get the same opening line. Pass: the director wins at least 3 of 4 and **every** director video scores at least 8.
3. The real cost per minute is measured.

If it does not pass, it stays switched off and nothing is lost: the automatic recipes keep working.

**Not covered by this test:** music, the presenter routes and live runs with new footage.

## 11. Risks

- **Too much text and effect looks cheap.** So there are upper limits, and the owner's score decides.
- **A text can still mislead** although every word is exact. Word lists are never complete, so four more nets stand behind them.
- **Good direction cannot save wrong footage.** Visuals stays more important.
- **Every video could start to look alike**, because AI models repeat themselves. So the director sees the client's last choices. That needs a memory per client (step 7 of `PLAN_editing.md`); without it, only variety inside one video is checked.
- **The test material is small:** few Urdu voices in the archive, and one viewer.

## 12. Decisions needed

**Coordinator: answered on 27 December.** The marked fallback is allowed, with conditions (section 6). The critic waits (section 7). The turns are set (section 9 and `roles/TURNS_AND_BUDGET.md`).

**Owner**
1. **"Build it"**, for steps A to C, after the merges. They cost nothing. The coordinator will ask.
2. Later, before step E: a written OK for up to $1.00. **It is not approved.** The $10.00 for tests is already fully divided between the other areas, so this would come on top, or be moved from another test.
