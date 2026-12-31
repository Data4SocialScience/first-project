# Report: label page, new checker, Coverr

Visuals lead, 27 December 2026. **Spent: $0.00.** No key was opened, no message was sent.

Pull requests: [51, checker and test set](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/51) and [53, Coverr](https://github.com/Data4SocialScience/content-engine-video-pipeline/pull/53). Not merged.

## Done
1. **The page for the 35 labels.** `roles\visuals\label-page\check-the-pictures.html`, opens in any browser. It plays each shot, shows the spoken words, asks the owner first and then shows my answer. At the end it gives one text to paste into the chat.
2. **Test set and checker, ready for Test A.** 69 items: the 35 shots, 2 text cards from the reviewer's list of faults, and 32 pairs with other words (8 in Urdu). The checker describes the picture without the words, then answers questions about the spoken words. It never receives a search word, so replacing the search word cannot make a bad clip pass.
3. **Coverr beside Pixabay, switched off.** Only free, real clips; no AI-made, premium or partner clips; at most 45 searches an hour.
4. **Drafts of three messages:** `2026-12-27_messages-to-send.md`. What happens with them is the owner's own matter (decision 17).
5. Plan, research and handover are up to date.

## Proof
- Page: I clicked through all 35 shots. All clips play, notes and the final text work. My test answers are deleted.
- Checker: 37 new tests pass. Without the owner's labels and a run approval the paid step refuses to start. Worst case of the full test: 98 cents.
- Coverr: 26 new tests pass, and so do the existing stock, Pexels, Pixabay and secret tests.

## The owner's answers (added later on 27 December)
**20 of 35 shots fit (57%), 14 do not, 1 unsure.** My own count was 24. We first differed in 8 shots, now in 7:

| Shot | Words (short) | Picture | Me | Owner |
|---|---|---|---|---|
| C2 | technique tweaks for aroma | coffee cup beside a book | yes | no: show the process |
| C11 | difference in every sip | text card | no | unsure: large, modern text with a question could fit |
| H7 | bright sunlight outside | luxury bathroom | yes | no |
| H8 | (sunlight outside) effortlessly | sun behind clouds | yes | no: gloomy |
| H12 | homegrown herbs | cutting garlic | yes | no: cooking, not growing |
| W4 | a refreshing walk | **woman on a skateboard** | no | first yes (the mood fits), then **no: "reject it"** |
| W5 | walking in daylight | couple walking in snow | yes | no: gloomy evening |
| W8 | more awake | close-up of a face in sunlight | no | yes |

- **The test is now harder.** At most 2 of 40 bad items may pass (none from the list of faults), and at most 4 of 28 good ones may be lost. Two people agreed on only 80% of the real shots, so it is quite possible that no model passes. Test A will still show which mistakes are clear errors and which are taste.
- I did not change the checker or the limits after seeing the answers. Otherwise the test would not be fair.
- **Decided by the owner:** the skateboard shot W4 must be rejected. So the owner's answers and the reviewer's list no longer disagree.

## The question: what is realistic without AI pictures?
**My estimate, not a measurement:** 8 to 9 of 10 fitting shots on everyday topics such as coffee, herbs or walking. About 7 of 10 on South Asian homes and families, exact things (a thermometer at 93 °C) and events, because the free libraries have few such clips.

**When nothing fits, in this order:**
1. Two other picture ideas for the same words. The checker's question stays the same.
2. A real photo with gentle movement.
3. The picture before or after stays longer, if it fits these words too.
4. The presenter, or a graphic for a number or a list.
5. A weak but harmless clip, clearly marked for the person at approval 2.

Never a text card as filler, and **a clip that contradicts its words blocks the video.** So hard topics should show few wrong pictures, but they will have less variety and more marked shots. If that is not good enough, the next choices are a paid library or AI pictures.

## Not tested
- **How well the checker judges.** Only Test A can show this.
- Coverr with a real key: real replies, and whether free files have no watermark.
- The full test suite. It needs a turn on the PC.

## Open
| For | What |
|---|---|
| Owner | The free Coverr key (no hurry) |
| Owner | The shared spend record at `C:\ProgramData\content-engine\spend.db`. Only the owner creates it, from `work\platform`. It is not there yet |
| Owner and coordinator | For Test A: an OpenAI and a Gemini key, the owner's approval for this run, the coordinator's go and the day |
| Coordinator | Outside a job, the spend record books each call at its highest price, at least 1 cent. The record will show more for Test A than the real cost; `score` shows the real cost |
| Editing | The licence list in `render_adapters.py`, then Coverr can go on |
| Who has `pipeline.py` | The Coverr credit in the post text, and Coverr in `_stock_stage_identity()` |
| Coordinator | Coverr forbids using its clips to evaluate AI models. We keep them out of the test. Daily checking of a clip is allowed in my reading, but not in plain words |

One existing test changed: the exact list of allowed key names now also holds `COVERR_API_KEY`.
