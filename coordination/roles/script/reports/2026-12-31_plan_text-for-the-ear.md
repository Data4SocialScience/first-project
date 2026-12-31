# Plan: a text for the ear, and a friendly conversation as a style (task S11)

Script lead, 31 December 2026. Nothing is built, nothing is spent. Basis: the owner's words in `feedback\2026-12-31_test-video-2.md` and the saved run `runs\test-video-2\20261231-142758` (job `job_74ace8079920`, script `art_8ce6871cfbc4`), read only.

## Why the text sounds written

Average words per sentence, counted the same way everywhere:

| Text | Words per sentence |
|---|---|
| The ten sentences the owner chose | 12.0 |
| The two model texts the writer is shown | 12.8 and 10.6 |
| Comparison sheet, new texts (solar, rain) | 16.2 and 19.3 |
| **Test video 2** | **24.1** (8 sentences, 1 of them speaks to the viewer) |

**Found in the saved run**
1. **The spoken words of the source got lost on the way. This is my own design.** The writer gets only short English notes, so that the Urdu does not sound translated. The source says میتھس; the note says "mathematics"; the writer made ریاضی of it. The source says "کون سی فصل بہتر ہے" (which crop is better); the note says "crop choices"; the writer made فصل چننے of it, which is also the word for picking a crop.
2. **"AI policy" was lost in the notes too.** The note says only "Pakistan's policy". Our instruction to the writer also says "never repeat", and no rule says that the subject keeps its name.
3. **All nine notes are packed into eight sentences.** No note tells of a person who does something: they hold plans, funds, lists of jobs and lists of skills. So the text became lists.
4. **The repair made the last part worse.** The fact check rightly refused one sentence. The writer then replaced it with a list of six skills. The last step, "read it aloud", polished the list and did not break it up.
5. **Nobody acted on the count.** The program counted the 24.1 words and saved them, for information only.

**Likely, not proven**
- The ten pairs show single sentences. They do not show how nine dry notes become a talk. I wrote them by hand; the program's writing model did not.
- The writing model is the cheapest one. It is not the only cause: the same model wrote the comparison texts. Whether a better one helps, only the sample shows.
- The comparison sheet asked which of two texts is better. It did not ask whether one sounds like a conversation. I read too much into it.

## What I would build
1. **Style as a choice of its own, beside the kind of video:** `teacher` (as today, saved) and `friend`. Friend = one voice that talks to the viewer like a friend, not two people in a dialogue. It asks, answers, reacts, uses short sentences. The next video uses `friend`. More styles can follow.
2. **For the ear, in every style:**
   - The subject keeps its full name in every part ("اے آئی پالیسی", not "پالیسی"). "Never repeat" will mean ideas, not the name.
   - Somebody does something: "the farmer asks AI which crop to plant".
   - Each note also carries the words the source really uses, such as میتھس. The rule for the writer: the word a young person in Pakistan says at school, in a shop or on the phone, often the English word in Urdu letters. The owner's cases (ریاضی, برقی رو, دھاتی رابطے, فصل چننے) become tests.
   - Fewer notes, told properly. At most three things in a list. The notes prefer real cases when the source has them.
3. **Notice a text for readers before the voice is paid:**
   - Free count: sentence length, name of the subject in each part, lists, sentences without a doer, words nobody says. The limits are set on the saved texts before the sample: the text of video 2 must fail, the ten chosen sentences must pass.
   - Then the second model marks sentences that nobody would say aloud (about 1 cent).
   - Marked sentences are rewritten once and pass the full fact check again. If the text still fails, the run stops before the voice and shows the sentences.

Facts and source check stay as they are. Every rewritten sentence is checked again; if the check refuses it, it does not stay.

Outside my area: the choice in the brief and the stop before the voice touch shared files (`brief.py`, `pipeline.py`). I need the coordinator's word for these two places.

## Sample before the next video
| Step | What the owner gets | Highest cost |
|---|---|---|
| 1 | A page with one short text in the friend style, written by me by hand (draft below). Question: is this the tone? The corrected text becomes the model for the writer | 0 |
| 2 | Three texts written by the program from the saved pages of video 2, no new search: friend; teacher with the new rules; friend from a better writing model. Mixed, without names, on the standard test sheet | $0.70 |
| 3 | The one or two texts the owner likes, spoken by the voice of the video | $0.30 |

**Together at most $1.00**, one yes from the owner in this chat before step 2. I expect clearly less: all writing steps of video 2 really cost about 1 cent and were booked with 10; its voice was booked with 13. The better model costs 20 times as much per word, which is most of the $0.70.

Order: build and test free, together with step 1; then steps 2 and 3; then the pull request. Nothing goes into main before test video 2 is finished.

**When it counts as good, fixed now:** the owner would use the friend text as it is or after small corrections, no word in it that nobody says, and the fact check supports every sentence. If only the better model reaches this, I propose that model with its price per video. If none does, the next video does not use the new style yet.

## Draft of the friend style (written by an AI model by hand, not by the program; no Urdu speaker has read it)
Same notes as video 2, but only some of the subjects. 10.4 words per sentence; about 45 seconds.

> بچے کو میتھ سمجھ نہیں آ رہی؟ اے آئی اسے آسان مثالوں اور گیمز سے سمجھا سکتی ہے۔
>
> اور بات صرف پڑھائی کی نہیں۔ پاکستان کی اپنی اے آئی پالیسی ہے۔ اس اے آئی پالیسی میں حکومت کہتی ہے: کسان کو اے آئی سے پتا چلے گا کہ کون سی فصل لگانا بہتر ہے۔ اور مریض گھر بیٹھے ڈاکٹر سے بات کر سکے گا۔
>
> اب آپ پوچھیں گے: اور میری جاب؟ دیکھیں، ڈرائیور اور ڈیلیوری والوں کی کچھ جابز کم ہو سکتی ہیں۔ لیکن نئی جابز بھی آ سکتی ہیں۔ کوئی اے آئی کو سکھائے گا، کوئی ڈیٹا کی حفاظت کرے گا، کوئی روبوٹ ٹھیک کرے گا۔
>
> بس ایک بات یاد رکھیں۔ اے آئی آپ کے بارے میں بہت کچھ جان سکتی ہے، اور کوئی اس کا غلط فائدہ بھی اٹھا سکتا ہے۔
>
> تو اے آئی سے ڈریں نہیں۔ اے آئی کو سیکھنا شروع کریں۔
