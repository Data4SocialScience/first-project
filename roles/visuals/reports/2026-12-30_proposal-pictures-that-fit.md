# Proposal: pictures that fit the people and show the subject

Visuals lead, 30 December 2026, for the coordinator. For any topic. Nothing here was paid; prices were read today on the official pages.

**In short:** searching for more words does not solve it; searching for the right people does help. First two free steps (find and check the people, draw the subject ourselves). What is left can be filled with AI-made pictures, if the owner allows a test.

**Decided by the coordinator on 30 December:** yes to both free steps. The test with made pictures starts only when the owner types it in the Visuals chat, not before 05:00. No message to Storyblocks: the owner deals with the libraries.

## The three goals

1. **The subject is seen in most shots (10 of 18).** Today 4 of 18; with every clip that came near the words at most 5, with product names allowed at most 6. So the library alone cannot reach it. Drawn clips stay welcome. In addition our own program draws over the real clip: the answer on a phone, a chat bubble, a frame around a sick leaf, two bars for 93 and 68 of 100. The content comes from the sentence, so it works for honey or prices as well. Free; Editing already draws numbers and titles this way (`graphics.py`).
2. **The people fit the sentence.** Script gives a note with every sentence (agreed today): who, man or woman, country, place, rich or poor, and things that can be shown without people. We search country and place first ("india village" has 33 clips, "farmer phone" none; counted by Script). A clip that shows somebody else is a fault, in the choice and in the last check. Today only the country counts, and only if it is named. If nobody fits: first a thing or a place without people, then a drawing of our own, then a made picture. Never "the nearest" person.
3. **The library is the limit.** So another source for the gaps, see the table.

## The sources

| Source | What it has for such people | Licence for paid client videos | Price |
|---|---|---|---|
| Pixabay (today) | In 6,258 saved clips and photos: 4 videos of Indian farmers or fields, 2 of Indians with a phone, 0 of an Indian home. Most of these searches were about AI. **Script's 38 later searches by country and place found more:** a farmer with a turban, a rickshaw driver with a phone, a bazaar in Rawalpindi, day workers, poor homes | As today | Free |
| Pexels | Not judged | As in our plan | Free, but gives out no new keys |
| Coverr | Not counted; part of it is AI-made | Allows apps like ours | Free, waits for "run the test" |
| **Storyblocks** | Indian farmer: 307 results; of the first 40 titles 14 name India or Bangladesh. Poor Indian home: 173 results; of the first 40 titles 1 fits | Made for apps like ours; needs a contract | Only by quote. Test keys are free |
| Shutterstock | Up to 20 million videos, not judged | Made for apps like ours; needs a contract | Only by quote |
| **Own drawings** | Numbers, phone, chat, map. No real people | Ours | Free |
| **AI-made pictures** | Exactly the person in the sentence | See below | 3 to 6 cents a picture |

## AI-made pictures, only on paper

- **Service:** Google Nano Banana 3, through our OpenRouter key; no new account. Google claims no ownership; we answer for the use.
- **Price:** $0.0336 per picture, $0.0504 in double size. I count 6 cents, because some text is billed too.
- **Per film minute:** 5 of about 17 shots, usually 1 to 2 tries: **$0.30 to $0.60**. The target for the whole film is $1.00 a minute, so this is the upper end. Moving AI video costs $0.07 a second, about $1.25 for the same 5 shots: too dear. Still pictures get our slow movement.
- **Cheaper second choice:** FLUX 3 Klein, from $0.008 a picture. Its licence for client videos is not cleared yet.
- **Fixed rules:** never a real person, a real event or a named place; the program stops at any name. Never where a real clip fits. YouTube demands the mark "AI use" for realistic pictures; the client must be told. Google puts an invisible mark into every picture.
- **A reported case is a real person too.** The Indian farmer with the mango plants comes from a news report. He gets a real clip and our own drawing, never a made picture.

## The test, if the owner allows it (at most $1.50)

| Part | What | At most |
|---|---|---|
| Ten pictures | Parts 2, 5 and 6. A second try only where the first has a fault. 6 cents each | $1.20 |
| Does the model see poor and rich, man and woman? | 24 answers on known clips, asked twice, and a check of the made pictures | $0.10 |
| Together | The program stops by itself at $1.50 | **$1.30** |

- **Sheet for the owner:** each made picture against the best real picture we know today, mixed, without saying which is which. This is harder than against the criticised picture, but it is the honest question: do we need made pictures at all?
- **Passed, fixed beforehand:** the made one fits better in 8 of 10 and none looks false. The model passes if it is right in 43 of 48 answers; otherwise its answer about the people is only a hint, not a fault.
- **Ready, both free rehearsals passed (30 December, 23:44):** orders, program and sheet are in `scripts/made_pictures/`.
- **Words for the owner to type in the Visuals chat:** "Run the test: 10 AI-made pictures, at most $1.50." The people check needs its own short yes.

## Three samples of our own drawings

`reports/drawing_samples/`, over real clips: the farmer with the app's answer, 93 and 68 of 100 over a Pakistani bazaar, the family at home with the AI's answer. Every word comes from the sentence.

**Not certain:** that the checking model reliably sees poor or rich, man or woman; the test above measures it. The titles at Storyblocks were read, the clips not watched.

**Pages read today:** [Google prices](https://ai.google.dev/gemini-api/docs/pricing), [Google terms](https://ai.google.dev/gemini-api/terms), [Nano Banana 3](https://openrouter.ai/google/gemini-nano-banana-3), [FLUX 3 Klein](https://openrouter.ai/black-forest-labs/flux-3-image-klein), [YouTube rule](https://support.google.com/youtube/answer/14328491?hl=en), [Storyblocks API](https://www.storyblocks.com/resources/business-solutions/api), [Shutterstock API](https://www.shutterstock.com/api/pricing), [Pexels API](https://www.pexels.com/api/), [Coverr](https://coverr.co/stock-video-footage/indian).
