# The script of test video 1, judged by the Script lead

30 December 2026. Job `job_bb62dca1bbe0`, folder `E:\content-engine\runs\test-video-1\20261229-012433` (only read). Topic: the impact of AI on society, Urdu, 60 seconds, viewers in Pakistan. Final script: `art_f6b653ac02af.bin` (the same text as `art_026a03eddaa4.bin`).

**Judgment: good enough to test the rest of the system, not good enough for a client. My own estimate is 5 to 6 out of 10.** The program's editor gave 7 to 9 per point. I am an AI model, not a native reader; nobody who reads Urdu has judged it yet.

## What is good
- It answers a clear question, has an order (what gets better, who gains, who is left behind, the risk) and a closing sentence.
- Neutral, no invented numbers or names. I compared all 8 sentences with the source page: each has its basis there, apart from the missing country (below).
- 761 characters, about 56 seconds at the 13.5 characters a second in the program.

## What is weak
1. **It rests on one short text.** The program counted 4 "verified" sources. Only one has content: the summary of one journal article (2,201 characters, `art_f79fe590b884.bin`). Two are only a title and menu words (`art_69547d9b8586.bin`, `art_4fbb1308503f.bin`), and one is a page that says "Making sure you're not a bot!" (`art_bf26ab89a582.bin`). In the extra search, one of three was a reCAPTCHA page (`art_cfa6cfce2119.bin`).
   Cause in the code: `_read_cited_page` in `src/vp/providers/ollama.py` accepts every page with 80 characters or more, unless it says "access denied". The old way of writing has no minimum number of usable sources.
2. **"Pakistan" is missing.** The article is only about Pakistan and the program's own outline says so twice. The script says it as if it were true everywhere. The fact check accepted it, and its own note for sentence 4 even mentions Pakistan.
3. **No example.** Nothing a viewer can picture: no clinic, no school, no person. The editor said this too, but approved. It follows from point 1: the source has no example. It probably also makes fitting clips harder to find (not tested).
4. **It repeats itself.** Parts 2 and 3 both say that work in finance, health and education gets better.
5. **The best ending was cut for length.** What should be done (education, fair access) was in the first draft; the length cut removed it. The last sentence is now vague.
6. **"The study warns ..."** although no study was mentioned before.

## The Urdu, as far as I can tell
Understandable and mostly correct, but it reads like a translated article, not like speech. Examples: `خدمات بنانے، سنبھالنے اور فراہم کرنے` (word for word "generate, manage and provide services"), `نابرابریوں کو پھر پیدا کر سکتے ہیں` ("recreate inequalities"), `ڈیٹا کا ارتکاز`, `الگورتھم میں نمائندگی کی کمی`. `مالیاتی، صحت اور تعلیم کے شعبوں` mixes two word forms. A native reader must decide.

## How often it was improved, and the cost
- **Once.** The fact check refused 1 of 8 sentences (the closing one), twice, also after an extra search. The writer replaced it; every other sentence stayed as it was. Then the check accepted all 8 sentences and the editor approved at the first reading. So the repair of single sentences from #106 has worked with the real writer. **Improving after the editor's no was not needed and is still unproven in a real run.**
- **17 cents booked** (research 8, writing 5, fact check 3, editor 1), about 2 minutes. The whole OpenRouter key had really been charged 7.5 cents by then, so the true cost is at most that.

## Against the written rules (`tests/script_eval/README.md`)
Rules 1 to 3 are met in this one run (it got through alone; the last check refused nothing; length 94% and a closing sentence). The rules ask for at least two runs in Urdu. Rule 4, a person who reads Urdu, is open.

## Recommended next: only real pages count as sources
A bot wall, or a page with only a title and a menu, no longer counts. The program goes on to the next search results until it has at least two usable pages from different publishers. If it cannot, it stops with a clear message before the writing is paid. The saved pages of this run are ready-made test cases, so building and testing is free. It touches `src/vp/providers/ollama.py`; the coordinator must give me the turn.

After that, in this order: (1) a finding about one country must name the country, in the writer's instructions and the fact check; (2) the length cut keeps the "what should be done" part and removes repetition first; (3) one concrete example per script when the sources have one.

The new way of writing (switched off) already asks for two sources, but it still has to pass its paid test first.

## Not done
No paid call, no code, no test run. Whether better sources really give a better score is my expectation, not a measurement.
